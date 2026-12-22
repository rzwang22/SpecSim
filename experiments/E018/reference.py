"""Only original integer traces, calibration and contract. No event-derived decisions."""

from experiments.E016.reference import (
    derive,
    compare,
    digest,
    check,
    FLOWS,
    HOLD,
    POOL,
    Y,
    SIZE,
)
from experiments.E017.reference import Schedule, summarize
from .options import options
from .legacy import ids, CODES


def name(k):
    return "-".join(str(x) for x in k)


def alias(f, r):
    members = sorted(HOLD if f in HOLD else set(FLOWS) - set(HOLD))
    return {f + c: members[(members.index(f) + r * j) % 4] + c for j, c in enumerate("ABCD")}


class Invoice(Schedule):
    def __init__(self, k, prices):
        a, r, f, rule, q, e, t, m = k
        super().__init__((a, None, t), None)
        self.source = alias(f, r)
        self.tariff = dict(a=q, b=1)
        self.lookup = prices
        self.terms = dict(d_exec=e, d_quote=q, block=None, replace=[])
        if m != "P":
            b, z = m.split("_")
            self.terms.update(
                block=int(b), replace=[s for s, flag in [("D1", "D"), ("V", "V")] if z in (flag, "R")]
            )

    def header(self):
        return dict(super().header(), protocol="priced-1", terms=self.terms)

    def invoice(self, k, t, details, group):
        if k == "W":
            return t
        binds = []
        rows = []
        for i, x in zip(group, details["queries" if k == "D1" else "inputs"], strict=True):
            s = self.source[i]
            prompt = getattr(self, "codes", CODES)[s]["ids"]
            binds.append([i, s, prompt])
            p = x.get("root", x.get("prefix"))
            rows.append([prompt + ids(p), [ids(path[len(p) :]) for path in x.get("paths", [])]])
        token = digest(["pythia-e012-fp32-eager-noKV-layout13-v1", k, rows])
        if k == "D1":
            t = self.terms["d_exec"]
        if k in self.terms["replace"]:
            check(token in self.lookup, "uncovered")
            t = self.lookup[token]
        details.update(bindings=binds, physical_key=token, charged=t)
        if k == "D1":
            self.paid = t
        return t

    def choose(self, active, emit):
        _, sizes, targets, pools = getattr(self, "corpus", (None, SIZE, Y, POOL))
        states = {}
        for i, n in active:
            s = self.source[i]
            pre = targets[s][:n]
            states[i] = (pre, sizes[s] + n, {z: q for z, q in pools[s, pre].items() if z[:-1] == pre})
        d = self.tariff["a"]
        opts = options(states, d)
        w = opts[0]
        u = opts[1] if len(opts) > 1 else None
        emit(
            "select",
            winner=w,
            runner=u,
            quoted=d,
            paid=self.paid,
            margin=w["N"] * u["T"] - u["N"] * w["T"] if u else None,
        )
        return w


def expected(k, prices=None):
    a, r, f, rule, q, e, t, m = k
    sched = Invoice(k, prices)
    x, _, model = derive(("4902", f, "equal", rule), name(k), switch=sched)
    return describe(x, model, sched, a)


def describe(x, model, sched, a):
    stats, _ = summarize(x, model, sched, a)
    for p, (first, period) in zip(
        stats["people"].values(),
        [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)],
        strict=True,
    ):
        late = [max(0, u - p["arrival"] - first - j * period) for j, u in enumerate(p["delivery"])]
        p["tiered"] = dict(
            late=late,
            max_late=max(late),
            first_late=next((j + 1 for j, z in enumerate(late) if z), None),
        )
    slots = [e["slots"] for e in model["events"] if e["event"] == "begin"]
    parts = [
        [[v["prefix"], v["paths"]] for v in e["inputs"]]
        for e in model["events"]
        if e["event"] == "start" and e["stage"] == "V"
    ]
    return dict(
        stats, sources=sched.source, path=[[s, p] for s, p in zip(slots, parts, strict=True)]
    ), model


def verify(k, raw, prices=None):
    x, model = expected(k, prices)
    compare(name(k), raw, model)
    return x
