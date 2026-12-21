"""Request admission and completion-driven batch scheduling on Engine.run."""

from collections import deque

from .batch_data import Member
from .budget import View, decide
from .shape import describe, tariff
from .engine import Engine
from .policy import Plan, Work, label


class BatchController:
    def __init__(self, members, mode, m, costs, resources, registrations, batch_budget, selector, rate):
        self.members = members
        self.batch_budget = batch_budget
        self.policy = selector if isinstance(selector, str) else "custom"
        if isinstance(selector, str):
            from .policies import POLICIES
            selector = POLICIES.get(selector)
            if selector is None:
                raise ValueError("unknown selector")
        self.selector = selector
        self.mode = mode
        self.ar = mode in ("ar", "ar_single")
        self.single = mode in ("single", "ar_single")
        self.m = m
        self.costs = costs
        self.rate = rate
        self.quotes = {}
        self.resources = resources
        self.registrations = registrations
        self.step = 0
        self.slots = {b: [None] * m for b in "AB"}
        self.waiting = deque()
        self.stopped = set()
        self.inputs = {}
        self.ready = {}  # batch -> unconsumed D
        self.gaps = {}
        self.target = "A"

    def register(self, now, work):
        self.registrations.append(dict(t_us=now, work_id=work.id, stage=work.stage))

    @property
    def other(self):
        return "B" if self.target == "A" else "A"

    def group(self, batch):
        return tuple(i for i in self.slots[batch] if i is not None)

    def balance(self):
        return len(self.group("B")) - len(self.group("A"))

    def initialize(self, engine):
        self.engine = engine
        self.emit = engine.emit
        config = {} if self.selector is None else dict(batch_budget=self.batch_budget, policy=self.policy)
        self.emit("scenario", mode=self.mode, m=self.m, costs=self.costs, resources=self.resources,
                  order=list(self.members), **config)
        for rid, member in self.members.items():
            self.emit("arrival", request_id=rid, **member.pool.settings)
            if member.limit:
                self.waiting.append(rid)
                self.emit("enqueue", request_id=rid)
            else:
                self.stop(rid, "limit")
        for _ in range(min(len(self.waiting), self.m * (1 if self.single else 2))):
            self.admit("A" if self.single or self.balance() >= 0 else "B")
        self.advance(())

    def admit(self, batch):
        if batch in self.ready:
            raise ValueError("cannot join a prepared batch")
        slot = self.slots[batch].index(None)
        rid = self.waiting.popleft()
        self.slots[batch][slot] = rid
        self.emit("admit", request_id=rid, batch=batch, slot=slot, balance=self.balance())

    def stop(self, rid, reason):
        if rid in self.stopped:
            raise ValueError("duplicate request stop")
        self.stopped.add(rid)
        self.emit("stop", request_id=rid, prefix=self.engine.requests[rid].prefix, reason=reason)
        for batch, slots in self.slots.items():
            if rid in slots:
                slot = slots.index(rid)
                slots[slot] = None
                self.emit("recycle", request_id=rid, batch=batch, slot=slot, balance=self.balance())

    def finish(self):
        if self.gaps:
            for rid, member in self.members.items():
                if rid not in self.stopped:
                    if member.prepared:
                        self.emit("discard", request_id=rid, producer=member.prepared.producer,
                                  selected=list(member.prepared.ids), reason="scenario_uncovered")
                        if self.selector is not None:
                            for node in member.pool.live.values():
                                self.emit("retire", request_id=rid, branch_id=member.prepared.root,
                                          path=node.path, node_id=node.node_id, producer=node.producer,
                                          round_id=node.round_id, reason="request_stopped")
                        member.prepared = None
                        member.pool.live.clear()
                        self.engine.requests[rid].pending.clear()
                    self.stop(rid, self.gaps.get(rid, "scenario_uncovered"))
            self.ready.clear()
            self.waiting.clear()
        if (self.inputs or self.quotes or self.ready or self.waiting or self.engine.occupied
                or self.stopped != self.members.keys()):
            raise RuntimeError("unfinished batch protocol")
        self.engine.stopped = True
        self.emit("end", covered=not self.gaps)

    def advance(self, deps):
        if not self.group(self.target):
            self.finish()
            return
        self.step += 1
        self.parallel = self.mode == "dual" and bool(self.group(self.other))
        self.d_ready = self.v_done = self.y_done = None
        self.deps = deps
        prepared = self.target in self.ready
        self.emit("step", target=self.target, draft=self.other if self.parallel else None,
                  slots={b: list(slots) for b, slots in self.slots.items()},
                  waiting=list(self.waiting), balance=self.balance(), prepared=prepared,
                  producer=self.ready.get(self.target),
                  fallback=self.mode == "dual" and not self.parallel and not prepared)
        self.launch(deps, prepared)

    def launch(self, deps, prepared):
        if self.ar:
            self.submit("V", self.target, deps)
        elif prepared:
            self.send()
        else:
            self.submit("D", self.target, deps)

    def submit(self, stage, batch, deps):
        work = Work(f"{self.step}.{batch}.{stage}", stage, batch, self.group(batch),
                    tuple(dict.fromkeys(deps)), self.resources[stage], round_id=self.step)
        self.engine.submit(work)
        return work

    def payload(self):
        if self.selector is None:
            return {}
        return dict(payload=[dict(request_id=r, selected=list(self.members[r].prepared.selected))
                             for r in self.group(self.target)])

    def choose(self, view):
        return decide(view, self.selector, self.costs)

    def send(self):
        if self.selector is not None:
            offers = (self.members[r].offer() for r in self.group(self.target))
            view = View(self.batch_budget, tuple(sorted(offers, key=lambda o: o.arrival)))
            decision = self.choose(view)
            for row in decision["allocations"]:
                self.members[row["request_id"]].bind(row["selected"])
            self.emit("select", policy=self.policy, producer=self.ready[self.target], **decision)
        deps = (*self.deps, self.ready[self.target])
        if self.costs["X"]:
            self.submit("X", self.target, deps)
        else:
            self.sent(deps)

    def sent(self, deps):
        producer = self.ready[self.target]
        self.emit("sent", batch=self.target, producer=producer, recipients=list(self.group(self.target)),
                  **self.payload())
        self.submit("V", self.target, (*deps, producer))
        if self.parallel:
            self.submit("D", self.other, deps)

    def start(self, work):
        if work.members != self.group(work.batch):
            raise ValueError("batch membership changed before dispatch")
        if work.stage == "X":
            return dict(source=self.ready[work.batch], **self.payload())
        if work.stage == "Y":
            return dict(source=self.verification.id)
        frozen = []
        for rid in work.members:
            member = self.members[rid]
            state = self.engine.requests[rid]
            if work.stage == "D":
                frozen.append(member.draft_input(state, work))
            else:
                bound = member.verification_input(state, work, ar=self.ar)
                if bound["producer"] != self.ready.get(work.batch):
                    raise ValueError("foreign draft")
                frozen.append(bound)
        self.inputs[work.id] = tuple(frozen)
        if work.stage == "D":
            return dict(inputs=[s.record() for s in frozen])
        rows = tuple(i["rows"] for i in frozen)
        record = dict(inputs=frozen, rows=sum(rows))
        if self.rate is not None:
            quote = self.invoice(work, rows)
            self.quotes[work.id] = quote
            record["execution"] = quote.record()
        return record

    def invoice(self, work, rows):
        return describe(self.rate, rows)

    def latency(self, work):
        """Engine asks once per dispatch, after start() has frozen the inputs."""
        if self.rate is not None and work.stage == "V":
            return self.quotes.pop(work.id).duration_us
        return self.costs[work.stage]

    def drafted(self, work):
        for rid, snapshot in zip(work.members, self.inputs.pop(work.id), strict=True):
            member = self.members[rid]
            status = member.publish(self.engine.requests[rid], work, snapshot, self.emit)
            if status == "draft_uncovered":
                self.gaps[rid] = status
        if all(self.members[rid].prepared for rid in work.members):
            self.ready[work.batch] = work.id
            self.emit("prepared", work)
        if work.batch == self.target:
            if self.gaps:
                self.finish()
            else:
                self.send()
        else:
            self.d_ready = self.engine.env.now
            self.parallel_id = work.id

    def verified(self, work):
        self.verification = work
        self.v_done = self.engine.env.now
        for rid, snapshot in zip(work.members, self.inputs.pop(work.id), strict=True):
            state = self.engine.requests[rid]
            self.members[rid].verify(state, work, snapshot, self.emit)
        if not self.ar:
            del self.ready[work.batch]
        if not self.ar and self.costs["Y"]:
            self.submit("Y", self.target, (work.id,))
        else:
            self.returned(work)

    def returned(self, work):
        self.y_done = self.engine.env.now
        self.return_id = work.id
        if not self.ar:
            self.emit("returned", batch=self.target, source=self.verification.id,
                      recipients=list(work.members))

    def complete(self, batch):
        # Called once after Engine releases every resource ending at this tick.
        for work in batch:
            if work.stage == "D":
                self.drafted(work)
            elif work.stage == "X":
                self.sent((work.id,))
            elif work.stage == "V":
                self.verified(work)
            else:
                self.returned(work)
        if self.y_done is not None and (not self.parallel or self.d_ready is not None):
            self.synchronize()

    def synchronize(self):
        work = self.verification
        self.emit("sync", target=self.target, verification=work.id, v_done_us=self.v_done,
                  y_done_us=self.y_done if not self.ar else None, d_ready_us=self.d_ready)
        for rid in work.members:
            state = self.engine.requests[rid]
            reason = self.members[rid].commit(state, work, self.emit)
            if reason == "target_uncovered":
                self.gaps[rid] = reason
            if reason:
                self.stop(rid, reason)
        if self.gaps:
            self.finish()
            return
        deps = (self.return_id, self.parallel_id) if self.parallel else (self.return_id,)
        self.refill(deps)

    def refill(self, deps):
        old = self.target
        if self.group(self.other):
            self.target = self.other
            self.emit("swap", previous=old, target=self.target, balance=self.balance())
        while self.waiting and None in self.slots[old]:
            self.admit(old)
        self.advance(deps)


def simulate(requests, *, mode="single", m=1, d=2, v=5, x=0, y=0, shared=False, reverse=False,
             case_id="batch", registrations=None, batch_budget=None, selector=None, events=None):
    """Consume a finite iterable once. All requests arrive together at time zero."""
    if mode not in ("single", "serial", "dual", "ar", "ar_single") or type(m) is not int or m <= 0:
        raise ValueError("expected a supported mode and positive capacity")
    requests = tuple(requests)
    ids = tuple(label(r["id"], "id") for r in requests)
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate request ID")
    rate = tariff(v) if isinstance(v, dict) else None
    if rate is not None and mode not in ("single", "ar_single"):
        raise ValueError("shape pricing requires one active batch")
    if (any(type(t) is not int or t < 0 for t in (d, x, y)) or not d
            or (rate is None and (type(v) is not int or v < 1))):
        raise ValueError("expected positive compute and nonnegative transfer durations")
    if type(shared) is not bool or type(reverse) is not bool:
        raise ValueError("expected boolean resource and registration flags")
    dynamic = selector is not None or batch_budget is not None
    if events or (dynamic and (mode != "single" or type(batch_budget) is not int
                              or not (callable(selector) or isinstance(selector, str)))):
        raise ValueError("expected empty event sink or valid single-batch selection settings")
    members = {r["id"]: Member(r, i if dynamic else None, drafting=mode != "ar_single")
               for i, r in enumerate(requests)}
    if dynamic and batch_budget < min(m, sum(r.limit > 0 for r in members.values())):
        raise ValueError("infeasible batch budget for active roots")
    resources = dict(D="compute" if shared else "draft", V="compute" if shared else "verify",
                     X="link", Y="link")
    costs = dict(D=d, V=rate.record() if rate else v, X=x, Y=y)
    ctl = BatchController(members, mode, m, costs, resources,
                          [] if registrations is None else registrations, batch_budget, selector, rate)
    plan = Plan(ids, {rid: () for rid in ids}, {}, (), None, None, {})
    return Engine(case_id, plan, ctl.latency, None, [] if events is None else events,
                  controller=ctl, reverse=reverse).run()
