"""Offline only. Reverse Bellman recursion on the fixed FIFO acyclic graph."""

from fractions import Fraction
from functools import cache
from itertools import product
import sys, json
from pathlib import Path
from experiments.E012.codec import unpack, canonical
from experiments.E013.work import save
from experiments.E014.frozen import public
from specsim.forest import distributions, select_vectors, MemberTime
from .inputs import FLOWS, DS, TAUS, ARR, inputs, arguments, rate, run

INITIAL = ((0,) * 4, (0, 1))


def optimize(start, menu, n=48):
    stats = dict(states=0, transitions=0, merged=0, labels=0)
    first = {"A": {}, "S": {}}

    @cache
    def edges(x):
        stats["states"] += 1
        groups = {}
        for a, y, c in menu(x):
            stats["transitions"] += 1
            z = a[0], y
            if z in groups:
                stats["merged"] += 1
            if z not in groups or (c, a) < groups[z]:
                groups[z] = (c, a)
        return groups

    @cache
    def visit(x, last):
        stats["labels"] += 1
        dest = {}
        for (mode, y), (cost, action) in edges(x).items():
            for s, (future, path) in visit(y, mode).items():
                count = s + int(bool(last) and mode != last)
                value = (cost + future, (action,) + path)
                for result in [dest] if last else [dest, first[mode]]:
                    if count not in result or value < result[count]:
                        result[count] = value
        return dest or {0: (0, ())}

    best = visit(start, "")

    def vector(xs):
        return [xs[s][0] if s in xs else None for s in range(n)]

    points = [Fraction(best[0][0] - v, s) for s, (v, p) in best.items() if s]
    result = dict(
        B=vector(best),
        paths=[best[s][1] if s in best else None for s in range(n)],
        first={i: vector(x) for i, x in first.items()},
        static={i: x[0] for i, x in first.items()},
        stats=stats,
        threshold=str(max([Fraction(0), *points])),
        switchable=bool(points),
    )
    visit.cache_clear()
    edges.cache_clear()
    return result


def envelope(c, tau):
    pairs = [(v + tau * s, s) for s, v in enumerate(c["B"]) if v is not None]
    t, j = min(pairs)
    return dict(ticks=t, s=j, ties=[s for v, s in pairs if v == t], path=c["paths"][j])


def advance(req, state, ids):
    counts, slots = state
    nxt = list(counts)
    for i in slots:
        r = req[i]
        end = counts[i] + 1
        while end < 12 and (r["id"], r["private_target"][:end]) in ids:
            end += 1
        nxt[i] = end
    pending = iter(k for k, v in enumerate(nxt) if not v)
    slots = tuple(i if nxt[i] < 12 else next(pending, None) for i in slots)
    return tuple(nxt), tuple(i for i in slots if i is not None)


def certificate(domain, f, d, arrivals=ARR):
    if (
        arrivals != ARR
        or domain not in ("R", "J")
        or f not in FLOWS
        or d not in DS
        or rate().minimum * 4 <= max(ARR)
    ):
        raise ValueError("outside proved domain")
    req = inputs()[f]
    curve = rate()

    @cache
    def offers(active):
        batch = []
        members = []
        width = []
        for i, k in active:
            r = req[i]
            who = r["id"]
            root = r["private_target"][:k]
            width.append(k + r["prompt_tokens"])
            batch.append(
                dict(
                    id=who, prefix=unpack(root), pool=[[unpack(p[k:]), q] for p, q in r["scores"][root]]
                )
            )
            members.append(MemberTime(who, i, 0, 1, 1, k, True))
        frame = public(batch, members, 0, d)
        h = tuple(width)
        items = [(("A", ()), curve.bill(h, (1,) * len(h)).ticks)]
        if domain == "R":
            winner = select_vectors("tree_rate", frame, curve, h)[1]["winner"]
            items.append((("S", tuple(map(tuple, winner["ids"]))), winner["T"]))
        else:
            for option in distributions(frame, "tree_rate"):
                ids = tuple((a.node.request_id, a.node.path) for a in option)
                rows = tuple(1 + sum(i == m.request_id for i, p in ids) for m in members)
                items.append((("S", ids), d + curve.bill(h, rows).ticks))
        return items

    def menu(x):
        lengths, slots = x
        if slots:
            for a, v in offers(tuple((i, lengths[i]) for i in sorted(slots))):
                yield a, advance(req, x, a[1]), v

    return dict(domain=domain, flow=f, d=d, **optimize(INITIAL, menu))


def witness(c, tau, out):
    dom, f, d = map(c.get, ("domain", "flow", "d"))
    key = f"offline/{dom}-{f}-{d}-{tau}"
    if tau in ("A", "S"):
        ticks, path = c["static"][tau]
        tau = 0
    else:
        choice = envelope(c, tau)
        ticks, path = choice["ticks"], choice["path"]
    args = arguments(key, f, d, tau)
    req = args["requests"]
    actions = []
    x = INITIAL
    for step, (mode, ids) in enumerate(path, 1):
        n, slots = x
        record = dict(
            step=step,
            members=[req[i]["id"] for i in slots],
            roots=[req[i]["private_target"][: n[i]] for i in slots],
        )
        actions.append(dict(record, stage="mode", action=mode))
        if dom == "J" and mode == "S":
            actions.append(dict(record, stage="tree", action=list(map(list, ids))))
        x = advance(req, x, tuple(map(tuple, ids)))
    raw, index = run(args, out, actions)
    log = raw["events"]
    actual = [(e["chosen"], []) for e in log if e["event"] == "route"]
    for e in log:
        if e["event"] == "select":
            actual[e["step"] - 1][1].extend(e["analysis"]["winner"]["ids"])
    if (
        x[1]
        or log[-1]["t_us"] != ticks
        or canonical(actual) != canonical(path)
        or [e["control"] for e in log if e["event"] == "receipt"] != actions
        or {e["request_id"]: e["prefix"] for e in log if e["event"] == "stop"}
        != {r["id"]: r["private_target"] for r in req}
    ):
        raise ValueError(("witness", key))
    passes = {r["id"]: True for r in req}
    for e in log:
        if e["event"] == "commit":
            i = e["request_id"]
            passes[i] &= (
                e["t_us"]
                <= ARR["ABCD".index(i[-1])] + 14000 + (len(e["prefix"]) - len(e["tokens"])) * 6000
            )
    return dict(index, drain=ticks, ok=[i for i in passes if passes[i]], receipts=len(actions))


def keys():
    return product(("R", "J"), FLOWS, DS)


def points(k):
    return (*TAUS, "A", "S", *([37, 38] if k == ("R", "S08", 4902) else []))


def full(items, check=True):
    if len(items) != 64:
        raise ValueError("coverage")
    costs = {}
    for c, k in zip(items, keys(), strict=True):
        if (c["domain"], c["flow"], c["d"]) != k:
            raise ValueError("key")
        if check and canonical(c) != canonical(make(k, None)):
            raise ValueError("certificate")
        values = [envelope(c, t) for t in TAUS]
        for a, b in zip(values, values[1:]):
            if not a["ticks"] <= b["ticks"] <= c["B"][0] or a["s"] < b["s"]:
                raise ValueError("envelope")
        for t, v in zip(TAUS, values):
            if k[0] == "J" and v["ticks"] > costs[k[1:], t]:
                raise ValueError("containment")
            costs[k[1:], t] = v["ticks"]


def make(k, out):
    c = certificate(*k)
    c["proofs"] = [witness(c, t, out) for t in points(k)]
    return c


def produce(out):
    from multiprocessing import Pool

    with Pool(4) as pool:
        rows = pool.starmap(make, [(k, out) for k in keys()])
    full(rows, False)
    save(out / "bounds.gz", rows)
    for dom, d in product(("R", "J"), DS):
        part = [x for x in rows if x["domain"] == dom and x["d"] == d]
        print(
            dom,
            d,
            *[sum(c["static"][m][0] for c in part) / 8 for m in "AS"],
            sum(c["B"][0] for c in part) / 8,
            *[sum(envelope(c, t)["ticks"] for c in part) / 8 for t in TAUS],
        )
    print(
        len(rows),
        sum(len(r["proofs"]) for r in rows),
        {k: sum(r["stats"][k] for r in rows) for k in rows[0]["stats"]},
    )


if __name__ == "__main__":
    produce(Path(sys.argv[1]))
