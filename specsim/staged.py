"""Staged draft protocol, using the original online queue, pool, verifier and settlement."""

from dataclasses import dataclass, replace
from .batch_data import Prepared
from .context import Contract, Curve
from .engine import Engine
from .forest import Forest, MemberTime, select_vectors
from .online import Online
from .policy import Plan, label
from .proposals import paths_result
from .service import validate
from .shape import tariff
from .verification import EOS
from .staged_rule import decide, Permits


@dataclass
class Layers:
    first: dict
    second: dict

    def read(self, stage, i, root, parent, t):
        if stage == "D1":
            return self.first.get((i, root))
        return self.second.get((i, root, parent))


def price(fees, stage, queries):
    h = [q["H"] + int(stage == "D2") for q in queries]
    width = max(h)
    band = sum(width > k for k in (8, 16, 24))
    if "a" in fees:
        ticks = fees["a" if stage == "D1" else "b"]
        if stage == "D1" and "total" in fees and all(q["remaining"] == 1 for q in queries):
            ticks = fees["total"]
        origin = "fixed"
    else:
        ticks, origin = fees[f"{stage}/{len(h)}/{band}"]
    if type(ticks) is not int or ticks < 1:
        raise ValueError("draft cost")
    return dict(
        n=len(h), width=width, pad=len(h) * width - sum(h), band=band, ticks=ticks, source=origin
    )


def public(offers, h, paid):
    order = tuple(sorted(offers, key=lambda o: o.arrival))
    members = tuple(MemberTime(o.request_id, o.arrival, 0, 1, 1, len(o.root), True) for o in order)
    return Forest(4, order, 0, paid, members), tuple(h[o.request_id] for o in order)


def best(view, h, curve):
    _, info = select_vectors("tree_rate", view, curve, h)
    w = info["winner"]
    return {k: w[k] for k in ("ids", "N", "T", "V", "S", "r", "source")}


class Staged(Online):
    protocol = "online-4"
    timed_tree = False

    def initialize(self, engine):
        self.engine, self.emit = engine, engine.emit
        self.boundary = ()
        self.closing = False
        self.prompt_sizes, self.service, self.missed = {}, {}, set()
        self.emit(
            "scenario",
            **self.header(),
            resources=self.resources,
            fees=self.fees,
            context=self.context.record(),
            m=self.m,
            batch_budget=4,
        )

    def header(self):
        return dict(protocol="staged-1", rule=self.rule)

    def freeze(self, prepared):
        if prepared:
            raise ValueError("cross-round candidates")
        self.roots = []
        for i in self.group("A"):
            r = self.members[i]
            root = self.engine.requests[i].prefix
            self.roots.append(
                dict(
                    request_id=i,
                    root=root,
                    round_id=r.ordinal,
                    H=self.prompt_sizes[i] + len(root),
                    remaining=r.limit - len(root),
                )
            )

    def launch(self, deps, prepared):
        self.freeze(prepared)
        natural = "A" if self.rule == "A" else "D"
        action, grant = self.permits.use(self.step, "begin", self.roots, natural)
        self.ar = action == "A"
        self.emit("begin", frozen=self.roots, natural=natural, action=action)
        if grant:
            self.emit("receipt", grant=grant)
        self.paid = 0
        self.submit("V" if self.ar else "D1", "A", deps)

    def start(self, w):
        if w.stage == "V":
            info = super().start(w)
            info["sources"] = [
                [self.members[x["request_id"]].pool.live[p].producer for p in x["paths"]]
                for x in info["inputs"]
            ]
            return info
        if w.members != tuple(x["request_id"] for x in self.roots):
            raise ValueError("membership drift")
        queries = (
            [dict(x, parent=x["root"], parent_id=None, producer=None) for x in self.roots]
            if w.stage == "D1"
            else self.branches
        )
        self.inputs[w.id] = queries
        quote = price(self.fees, w.stage, queries)
        self.quotes[w.id] = quote
        return dict(queries=queries, quote=quote)

    def latency(self, w):
        if w.stage == "V":
            return super().latency(w)
        ticks = self.quotes.pop(w.id)["ticks"]
        self.paid += ticks
        return ticks

    def release_draft(self, w):
        pools = {i: [] for i in w.members}
        for q in self.inputs.pop(w.id):
            i, root, p = q["request_id"], q["root"], q["parent"]
            edges = self.source.read(w.stage, i, root, p, self.engine.env.now)
            nodes = None
            if edges is not None:
                nodes = []
                seen = set()
                for edge in edges:
                    if type(edge) not in (tuple, list) or len(edge) != 2:
                        raise ValueError("edge schema")
                    token, score = edge
                    if type(token) is not str or len(token) != 1 or token in seen:
                        raise ValueError("duplicate or invalid token")
                    seen.add(token)
                    nodes.append([p + token, score])
            self.emit("read", w, request_id=i, branch_id=p, query=q, nodes=nodes)
            if nodes is None:
                self.gaps[i] = "draft_uncovered"
                self.emit(
                    "gap",
                    w,
                    request_id=i,
                    branch_id=p,
                    confirmed=root,
                    offset=len(p),
                    reason=self.gaps[i],
                )
                continue
            cap = 1000 if w.stage == "D1" else self.members[i].scores[p]
            if (
                len(nodes) > (2 if w.stage == "D1" else 1)
                or any(len(path) != len(p) + 1 or type(s) is not int or s < 0 for path, s in nodes)
                or sum(s for _, s in nodes) > cap
            ):
                raise ValueError("invalid branch mass or width")
            pools[i].extend(nodes)
        if self.gaps:
            self.finish()
            return
        if w.stage == "D1":
            self.ready["A"] = w.id
        for i, edges in pools.items():
            self.publish_layer(i, w, edges)
        self.emit("published", w, count=sum(map(len, pools.values())))
        view, h = public(
            [self.members[i].offer() for i in w.members],
            {r["request_id"]: r["H"] for r in self.roots},
            self.paid,
        )
        self.resolve(w, view, h)

    def resolve(self, w, view, h):
        self.selected(w, view, h, best(view, h, self.context.quote))

    def selected(self, w, view, h, win):
        if w.stage == "D1":
            self.branches = []
            for x in self.roots:
                for node in self.members[x["request_id"]].pool.live.values():
                    if x["remaining"] >= 2 and node.token != EOS:
                        self.branches.append(
                            dict(x, parent=node.path, parent_id=node.node_id, producer=node.producer)
                        )
            extra = price(self.fees, "D2", self.branches) if self.branches else None
            parents = tuple(
                (o.remaining, tuple(a.score for a in o.options if a.score and a.node.token != EOS))
                for o in view.offers
            )
            cap, natural, reason = decide(
                self.rule,
                h,
                parents,
                self.context.quote,
                self.paid,
                extra and extra["ticks"],
                win["N"],
                win["T"],
            )
            extend, grant = self.permits.use(self.step, "extend", self.roots, natural)
            if extend and not extra:
                raise ValueError("ineligible grant")
            self.emit(
                "extension",
                shallow=win,
                extra=extra,
                upper=cap,
                natural=natural,
                reason=reason,
                action=extend,
            )
            if grant:
                self.emit("receipt", grant=grant)
            if extend:
                self.submit("D2", "A", (w.id,))
                return
        full = w.stage == "D2"
        self.emit(
            "select",
            winner=win,
            paid=self.paid,
            rho2=[win["N"], win["T"]] if full else None,
            missing=None if full else ("stopped" if self.branches else "ineligible"),
        )
        self.bind_v(w, win)

    def bind_v(self, w, win):
        for i in w.members:
            m = self.members[i]
            m.bind([m.pool.live[p].node_id for r, p in win["ids"] if r == i])
        self.submit("V", "A", (w.id,))

    def publish_layer(self, i, w, edges):
        m, state = self.members[i], self.engine.requests[i]
        if w.stage == "D1":
            m.scores = {}
        m.scores.update(edges)
        snapshot = m.pool.snapshot(state, replace(w, parent=state.prefix, round_id=m.ordinal))
        result = paths_result(snapshot, [p for p, _ in edges])

        def record(event, job, **fields):
            if event == "pending":
                self.emit(event, job, **fields, score=m.scores[fields["path"]], round_id=m.ordinal)

        m.pool.publish(state, w, snapshot, result, record)
        m.prepared = Prepared(
            self.ready["A"], state.prefix, m.ordinal, tuple(n.node_id for n in m.pool.live.values())
        )

    def complete(self, batch):
        (w,) = batch
        if w.stage == "V":
            super().complete(batch)
        else:
            self.release_draft(w)


def prices(curve, fees):
    """Validate even unvisited cells. Own the snapshot, including its nested values."""
    if type(curve) is not Curve or type(fees) is not dict:
        raise ValueError("staged price contract")
    curve = Curve(curve.cells)
    if any(type(s) is not str for _, s in curve.cells) or any(type(k) is not str for k in fees):
        raise ValueError("price labels")
    if set(fees) in ({"a", "b"}, {"a", "b", "total"}):
        if any(type(v) is not int or v <= 0 for v in fees.values()) or (
            "total" in fees and fees["total"] != fees["a"] + fees["b"]
        ):
            raise ValueError("scalar draft price")
        return curve, fees.copy()
    domain = {
        f"{stage}/{n}/{b}"
        for stage, limit in (("D1", 2), ("D2", 4))
        for n in range(1, limit + 1)
        for b in range(4)
    }
    if set(fees) != domain or any(
        type(v) not in (list, tuple)
        or len(v) != 2
        or type(v[0]) is not int
        or v[0] <= 0
        or type(v[1]) is not str
        or v[1] not in ("bin", "count", "global")
        for v in fees.values()
    ):
        raise ValueError("shape price contract")
    return curve, {k: list(v) for k, v in fees.items()}


def execute(
    requests, source, curve, fees, rule="L", case="example", deadlines=None, reverse=False, plan=None
):
    if rule not in ("A", "L", "F", "U"):
        raise ValueError("staged domain")
    return drive(
        requests,
        source,
        curve,
        fees,
        rule,
        case,
        deadlines,
        reverse,
        plan,
        Staged,
        dict(D1="draft", D2="draft", V="verify"),
        Permits(case, plan),
        0,
    )


def drive(
    requests,
    source,
    curve,
    fees,
    rule,
    case,
    deadlines,
    reverse,
    plan,
    controller,
    resources,
    permits,
    tau,
):
    curve, fees = prices(curve, fees)
    items = tuple(requests)
    ids = [label(r["id"], "id") for r in items]
    if len(ids) != len(set(ids)) or any(
        type(r["arrival_us"]) is not int
        or r["arrival_us"] < 0
        or (r.get("budget"), r.get("depth"), r.get("capacity")) != (3, 2, 4)
        or any(type(r[k]) is not int for k in ("budget", "depth", "capacity"))
        or any(type(r.get(k, 0)) is not int or r.get(k, 0) != 0 for k in ("goal", "phase_cap"))
        or r.get("method") != "tree"
        or "service" in r
        or "scores" in r
        or "drafts" in r
        for r in items
    ):
        raise ValueError("staged domain")
    if deadlines is None:
        deadlines = {i: dict(first_budget_us=14000, period_us=6000) for i in ids}
    validate(ids, deadlines)
    regs = []
    ctl = controller(
        {},
        "single",
        2,
        dict(X=0, Y=0),
        resources,
        regs,
        4,
        select_vectors,
        tariff(dict(kind="fixed")),
    )
    ctl.permits, ctl.tau = permits, tau
    ctl.context = Contract(curve, curve)
    ctl.rule, ctl.fees, ctl.source = rule, fees, source
    schedule = [
        (r["arrival_us"], rank, dict(r, service=deadlines[r["id"]]))
        for rank, r in enumerate(sorted(items, key=lambda x: x["arrival_us"]))
    ]
    log = Engine(
        case,
        Plan((), {}, {}, (), None, None, {}),
        ctl.latency,
        None,
        [],
        controller=ctl,
        reverse=reverse,
        notifications=schedule,
    ).run()
    if ctl.permits.left:
        raise ValueError("unused grant")
    return dict(events=log, registrations=regs, plan=plan)
