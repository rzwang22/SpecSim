"""Finite external arrivals, with the existing single-batch work and settlement protocol."""

from .batch_data import Member
from .batches import BatchController
from .engine import Engine
from .policy import Plan, label
from .shape import tariff
from .state import Request


class Online(BatchController):
    admission = None
    context = None
    routing = None

    def invoice(self, work, rows):
        if self.context is None:
            return super().invoice(work, rows)
        lengths = tuple(self.prompt_sizes[i] + len(self.engine.requests[i].prefix) for i in work.members)
        return self.context.charge.bill(lengths, rows)

    def choose(self, view):
        if self.protocol != "online-4":
            return super().choose(view)
        from time import perf_counter_ns
        from .forest import Forest, MemberTime
        start = perf_counter_ns()
        if self.timed_tree:
            members = []
            for o in view.offers:
                r = o.request_id
                u = self.service[r]
                members.append(MemberTime(r, u["rank"], u["s"], u["first_budget_us"], u["period_us"],
                                          len(o.root), r not in self.missed))
            view = Forest(view.budget, view.offers, self.begin, self.engine.env.now, tuple(members))
        if self.context is None:
            result = super().choose(view)
        else:
            from .forest import select_vectors
            from .budget import freeze
            h = tuple(self.prompt_sizes[o.request_id] + len(o.root) for o in view.offers)
            picks, analysis = select_vectors(self.policy, view, self.context.quote, h,
                                             force=self.interventions.get(self.step))
            result = dict(freeze(view, picks), analysis=analysis)
            self.interventions.pop(self.step, None)
        if self.selection_ns is not None:
            self.selection_ns.append(perf_counter_ns() - start)
        return result

    def initialize(self, engine):
        self.engine, self.emit = engine, engine.emit
        config = {} if self.ar else dict(batch_budget=self.batch_budget, policy=self.policy)
        if self.context is not None:
            self.prompt_sizes = {}
            config["context"] = self.context.record()
            config["admission_proxy"] = dict(D=0 if self.ar else self.costs["D"], V=self.rate.base)
        if self.admission:
            config["admission"] = self.admission.identity
        if self.routing:
            config["routing"] = self.routing.header()
        self.emit(
            "scenario",
            protocol="online-6" if self.routing else self.protocol if self.context is None else "online-5",
            mode=self.mode,
            m=self.m,
            costs=self.costs,
            resources=self.resources,
            **config,
        )
        self.boundary = ()
        self.closing = False
        self.service = {}
        self.missed = set()

    def refill(self, deps):
        # Engine will deliver all other signals at this same virtual instant.
        self.boundary = deps
        if self.timed_tree:
            for r in self.group("A"):
                t = self.service[r]
                if self.engine.env.now > t["s"] + t["first_budget_us"] + self.before[r]*t["period_us"]:
                    self.missed.add(r)

    def finish(self):
        # A D gap or a synchronized target gap requests termination. Let
        # Engine deliver the remaining same-tick arrivals before closing.
        if not self.gaps:
            raise RuntimeError("unexpected termination outside a boundary")
        self.closing = True

    def notify(self, messages, closed):
        for rank, spec in messages:
            # The Rank is an ordinal, never a timestamp or the physical slot.
            pure = self.mode == "ar_single"
            member = Member(spec, None if pure else rank, drafting=not pure)
            rid = member.rid
            if self.context is not None:
                h = spec.get("prompt_tokens")
                if type(h) is not int or h < 1:
                    raise ValueError("expected positive public prompt length")
                self.prompt_sizes[rid] = h
                member.pool.settings["prompt_tokens"] = h
            self.members[rid] = member
            self.engine.requests[rid] = Request(rid)
            public = spec.get("service", {}) if self.protocol in ("online-3", "online-4") else {}
            if public:
                self.service[rid] = dict(rank=rank, s=self.engine.env.now, **public)
            self.emit("arrival", request_id=rid, rank=rank, **member.pool.settings, **public)
            if member.limit:
                self.waiting.append(rid)
                self.emit("enqueue", request_id=rid)
            else:
                self.stop(rid, "limit")
        if self.closing:
            super().finish()
            return
        if self.boundary is None:
            return
        if self.waiting or self.group("A"):
            count = min(len(self.waiting), self.slots["A"].count(None))
            if self.admission:
                participants = None
                if self.protocol in ("online-3", "online-4"):
                    from .admission import Participant
                    group = [r for r in self.slots["A"] if r is not None]
                    eligible = list(self.waiting)[:len(self.slots["A"])-len(group)]
                    participants = tuple(
                        Participant(c=len(self.engine.requests[r].prefix), **self.service[r])
                        for r in group + eligible
                    )
                decision = self.admission.decide(
                    self.engine.env.now, list(self.slots["A"]), list(self.waiting),
                    self.step + 1, self.mode == "ar_single", self.costs, participants,
                )
                self.emit("decision", **decision)
                count = decision["a"]
            for _ in range(count):
                self.admit("A")
        if self.group("A"):
            deps, self.boundary = self.boundary, None
            if self.timed_tree:
                self.begin = self.engine.env.now
                self.before = {r: len(self.engine.requests[r].prefix) for r in self.group("A")}
            self.advance(deps)
        elif closed:
            super().finish()


def simulate(
    requests,
    *,
    m=1,
    mode="single",
    d=2,
    x=0,
    y=0,
    v=None,
    selector=None,
    batch_budget=None,
    case_id="batch",
    registrations=None,
    reverse=False,
    events=None,
    admission=None,
    deadlines=None,
    forest=False,
    selection_ns=None,
    context=None,
    interventions=None,
    routing=None,
):
    """Only the event source materializes the plan. No jobs or requests in the initial engine."""
    items = tuple(requests)
    ids = [label(r["id"], "id") for r in items]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate request ID")
    if any(type(r.get("arrival_us")) is not int or r["arrival_us"] < 0 for r in items):
        raise ValueError("expected a nonnegative integer arrival_us")
    if (
        type(m) is not int
        or m < 1
        or type(reverse) is not bool
        or events
        or any(type(n) is not int or n < 0 for n in (d, x, y))
        or not d
    ):
        raise ValueError("invalid online capacity, cost or event sink")
    if mode == "ar_single":
        if batch_budget is not None or selector is not None:
            raise ValueError("AR has no draft selector or batch budget")
    elif (
        mode != "single"
        or type(batch_budget) is not int
        or batch_budget < m
        or not (isinstance(selector, str) or callable(selector))
    ):
        raise ValueError("expected single SD with selector and B >= m")
    rate = tariff({"kind": "fixed"} if v is None else v)
    resources = dict(D="draft", X="link", V="verify", Y="link")
    costs = dict(D=d, X=x, V=rate.record(), Y=y)
    timed = False
    if type(forest) is not bool or (forest and deadlines is None):
        raise ValueError("online-4 requires public deadlines")
    if forest and mode != "ar_single":
        from .forest import RULES, select
        from .pricing import Priced
        from functools import partial
        if selector in RULES:
            timed = True
            name = selector
            selector = Priced(partial(select, name))
        elif selector not in ("trim", "efficiency"):
            raise ValueError("unknown online-4 selector")
    controller = Online
    if routing is not None:
        from .routing import Routed
        if context is None or not timed or name != "tree_rate" or admission != "fill" or interventions is not None:
            raise ValueError("incompatible routing")
        controller = Routed
    ctl = controller(
        {},
        mode,
        m,
        costs,
        resources,
        [] if registrations is None else registrations,
        batch_budget,
        selector,
        rate,
    )
    if context is not None:
        from .context import Contract
        if (not isinstance(context, Contract) or not forest or m > 2 or x or y
                or rate.kind != "fixed" or (not timed and not ctl.ar and ctl.policy != "efficiency")):
            raise ValueError("expected context-aware single batch with a fixed admission proxy")
        ctl.context = context
        from .intervention import legacy
        ctl.interventions = legacy(interventions,ids,ctl.ar)
        if ctl.interventions and max(ctl.interventions)>sum(s["limit"] for s in items):
            raise ValueError("action beyond the longest possible trajectory")
        if not ctl.ar and not timed:
            timed, name = True, ctl.policy
    elif interventions is not None:
        raise ValueError("interventions require vector pricing")
    if routing is not None:
        ctl.routing = routing
        ctl.resources["W"] = "switch"
        ctl.costs["W"] = routing.tau
    ctl.timed_tree = timed
    ctl.selection_ns = selection_ns
    if timed:
        ctl.policy = name
    from .admission import Admission
    ctl.admission = None if admission is None else Admission(admission, m, deadlines is not None)
    ctl.protocol = "online-2" if ctl.admission else "online-1"
    if deadlines is not None:
        from .service import validate
        if not ctl.admission:
            raise ValueError("online-3 requires explicit admission")
        validate(ids, deadlines)
        items = tuple(dict(s, service=dict(deadlines[s["id"]])) for s in items)
        ctl.protocol = "online-4" if forest else "online-3"
    schedule = [
        (s["arrival_us"], rank, s) for rank, s in enumerate(sorted(items, key=lambda s: s["arrival_us"]))
    ]
    engine = Engine(
        case_id,
        Plan((), {}, {}, (), None, None, {}),
        ctl.latency,
        None,
        [] if events is None else events,
        controller=ctl,
        reverse=reverse,
        notifications=schedule,
    )
    log = engine.run()
    if context is not None:
        from .intervention import exhausted
        exhausted(ctl.interventions)
    if routing is not None:
        routing.permits.close()
    return log
