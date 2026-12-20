"""Finite external arrivals, with the existing single-batch work and settlement protocol."""

from .batch_data import Member
from .batches import BatchController
from .engine import Engine
from .policy import Plan, label
from .shape import tariff
from .state import Request


class Online(BatchController):
    admission = None

    def initialize(self, engine):
        self.engine, self.emit = engine, engine.emit
        config = {} if self.ar else dict(batch_budget=self.batch_budget, policy=self.policy)
        if self.admission:
            config["admission"] = self.admission.identity
        self.emit(
            "scenario",
            protocol=self.protocol,
            mode=self.mode,
            m=self.m,
            costs=self.costs,
            resources=self.resources,
            **config,
        )
        self.boundary = ()
        self.closing = False
        self.service = {}

    def refill(self, deps):
        # Engine will deliver all other signals at this same virtual instant.
        self.boundary = deps

    def finish(self):
        # A D gap or a synchronized target gap requests termination. Let
        # Engine deliver the remaining same-tick arrivals before closing.
        if not self.gaps:
            raise RuntimeError("unexpected termination outside a boundary")
        self.closing = True

    def notify(self, messages, closed):
        for rank, spec in messages:
            # The Rank is an ordinal, never a timestamp or the physical slot.
            member = Member(spec, None if self.ar else rank, drafting=not self.ar)
            rid = member.rid
            self.members[rid] = member
            self.engine.requests[rid] = Request(rid)
            public = spec.get("service", {}) if self.protocol == "online-3" else {}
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
                if self.protocol == "online-3":
                    from .admission import Participant
                    group = [r for r in self.slots["A"] if r is not None]
                    eligible = list(self.waiting)[:len(self.slots["A"])-len(group)]
                    participants = tuple(
                        Participant(c=len(self.engine.requests[r].prefix), **self.service[r])
                        for r in group + eligible
                    )
                decision = self.admission.decide(
                    self.engine.env.now, list(self.slots["A"]), list(self.waiting),
                    self.step + 1, self.ar, self.costs, participants,
                )
                self.emit("decision", **decision)
                count = decision["a"]
            for _ in range(count):
                self.admit("A")
        if self.group("A"):
            deps, self.boundary = self.boundary, None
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
    ctl = Online(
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
    from .admission import Admission
    ctl.admission = None if admission is None else Admission(admission, m, deadlines is not None)
    ctl.protocol = "online-2" if ctl.admission else "online-1"
    if deadlines is not None:
        from .service import validate
        if not ctl.admission:
            raise ValueError("online-3 requires explicit admission")
        validate(ids, deadlines)
        items = tuple(dict(s, service=dict(deadlines[s["id"]])) for s in items)
        ctl.protocol = "online-3"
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
    return engine.run()
