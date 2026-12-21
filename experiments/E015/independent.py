"""Independent input-only forward shortest paths. All arcs from joint bit sets."""

from fractions import Fraction
from functools import cache
from itertools import product
from collections import defaultdict
from experiments.E014.reference import original, estimate, check, same, unique, subsets, bill

F = tuple("S%02d" % i for i in range(1, 9))
TR = ("S01", "S04", "S05", "S06")
HO = tuple(i for i in F if i not in TR)
D = (2000, 3000, 4000, 4902)
T = (0, 125, 500, 1250)
G = ("equal", "tiered")
K = ("A", "S", "mask", "alternate")
B = (13013, 23013, 33013)


def points(domain, f, d):
    return [*T, "A", "S"] + ([37, 38] if (domain, f, d) == ("R", "S08", 4902) else [])


def lower(c, t):
    if t in ("A", "S"):
        return (*c["static"][t], 0)
    val, s = min((x + t * i, i) for i, x in enumerate(c["B"]) if x is not None)
    return val, c["paths"][s], s


@cache
def arcs(f, x):
    # No slots needed here. With mandatory filling, the first two incomplete IDs are active.
    _, sizes, y, tree = original()
    ids = [f + c for c in "ABCD"]
    rank = {i: n for n, i in enumerate(ids)}
    live = [i for n, i in enumerate(ids) if x[n] < 12][:2]
    root = {i: y[i][: x[rank[i]]] for i in live}
    h = [sizes[i] + len(root[i]) for i in live]
    opts = []
    for sub in subsets("tree_rate", live, root, rank, tree):
        picked = tuple((i, p) for i, p, q in sub)
        key = tuple((rank[i], len(p) - len(root[i]), p) for i, p in picked)
        after = list(x)
        r = []
        for i in live:
            depth = max([len(root[i])] + [len(p) for j, p in picked if i == j and y[i].startswith(p)])
            after[rank[i]] = depth + 1
            r.append(1 + sum(i == j for j, p in picked))
        fee = bill(estimate(0), h, r)["ticks"]
        opts.append((fee, 1000 * len(live) + sum(q for i, p, q in sub), key, picked, tuple(after)))
    return opts


@cache
def forward(domain, f, d):
    layers = [{} for _ in range(49)]
    layers[0][(0, 0, 0, 0), (0, 1)] = {("", 0, ""): (0, ())}
    first = {"A": {}, "S": {}}
    states = edges = merged = labels = 0
    for total, layer in enumerate(layers):
        for (x, order), paths in layer.items():
            states += 1
            labels += len({a for a, s, z in paths})
            if total == 48:
                for (a, s, z), v in paths.items():
                    first[z][s] = min(v, first[z].get(s, v))
                continue
            opts = arcs(f, x)
            ar = opts[0]
            check(not ar[3], "root")
            if domain == "R":
                opts = [min(opts, key=lambda e: (-Fraction(e[1], d + e[0]), e[0], len(e[3]), e[2]))]
            branches = [("A", ar), *(("S", e) for e in opts)]
            edges += len(branches)
            merged += len(branches) - len(set((a, e[-1]) for a, e in branches))
            for mode, (price, _, _, ids, nxt) in branches:
                to_fill = [i for i, n in enumerate(nxt) if n < 12 and i not in order][:2]
                slots = list(order)
                for i, a in enumerate(order):
                    if nxt[a] == 12:
                        slots[i] = to_fill.pop(0) if to_fill else None
                state = nxt, tuple(u for u in slots if u is not None)
                dst = layers[sum(nxt)].setdefault(state, {})
                cost = price + (d if mode == "S" else 0)
                for (a, s, z), (v, path) in paths.items():
                    k = mode, s + int(bool(a) and a != mode), z or mode
                    if k not in dst or v + cost <= dst[k][0]:
                        val = v + cost, path + ((mode, ids),)
                        dst[k] = min(val, dst.get(k, val))
    reachable = set(first["A"]) | set(first["S"])
    best = {s: min(r[s] for r in first.values() if s in r) for s in reachable}
    line = lambda r: [r[j][0] if j in r else None for j in range(48)]
    threshold = max([Fraction(0)] + [Fraction(best[0][0] - v[0], s) for s, v in best.items() if s])
    return dict(
        domain=domain,
        flow=f,
        d=d,
        B=line(best),
        paths=[best[j][1] if j in best else None for j in range(48)],
        first={a: line(r) for a, r in first.items()},
        static={a: r[0] for a, r in first.items()},
        switchable=len(best) > 1,
        threshold=str(threshold),
        stats=dict(states=states, transitions=edges, merged=merged, labels=labels),
    )


def validate(rows):
    keys = list(product(("R", "J"), F, D))
    index = unique((((c["domain"], c["flow"], c["d"]), c) for c in rows), keys)
    for k in keys:
        item = index[k].copy()
        proofs = item.pop("proofs")
        expected = forward(*k)
        same(item, expected, k)
        for t, w in zip(points(*k), proofs, strict=True):
            check(
                w["case"] == "offline/%s-%s-%d-%s" % (*k, t) and lower(expected, t)[0] == w["drain"],
                ("witness", k, t),
            )
    return index
