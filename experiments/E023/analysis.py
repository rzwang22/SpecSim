"""Prospective analysis. Times in ns, predictions in ticks until explicitly scaled."""

from collections import defaultdict, Counter
from fractions import Fraction as Q
from .integrity import check, bound
from .plan import ARMS, forecast, population
from .order import independent


def mean(xs):
    a = list(xs)
    return Q(sum(a), len(a))


def pool(seq):
    check(
        seq and all(len(r) == 4 and all(type(v) in (int, Q) and v >= 0 for v in r) for r in seq),
        "clock",
    )
    c = [mean(column) for column in zip(*seq)]
    i, l, h, r = c
    t = min(i, l)
    g = t - h
    within = mean(min(x, y) - u for x, y, u, _ in seq)
    return dict(
        C=c,
        fixed=[a for a, x in zip("IL", c) if x == t],
        G=g,
        J=(r - h) / 2,
        I_H=i - h,
        L_H=l - h,
        R_H=r - h,
        relative=g / t if t else None,
        within=within,
        bias=g - within,
    )


def direction(p, u):
    return "tie" if not u else "hit" if (p <= 0) == (u < 0) else "miss"


def gate(x, errors):
    if errors.get("visited") or errors.get("output"):
        return "incomparable", False
    aligned = not any(v for k, v in errors.items() if k != "ppm")
    return "complete", aligned and all(x[k] > 0 for k in "G J D G_count G_comb".split())


def swap(c, a, d):
    i, l, h, r = c
    q = Q(d, 16)
    return min(i + q * (a == "I"), l + q * (a == "L")) - h - q * (a == "H")


def total(x):
    return list(map(sum, zip(*x.values(), strict=True)))


def mechanisms(rows, route, group):
    c = pool([total(rows)])
    x, y, h, r = c["C"]
    u = sum(v[route[f] == "L"] for f, v in rows.items())
    w = x + y - u
    part = defaultdict(list)
    for f, v in rows.items():
        part[group[f]].append(v)
    count = sum(min(sum(v[0] for v in vs), sum(v[1] for v in vs)) for vs in part.values())
    return dict(
        c,
        D=Q(w - u, 2),
        G_count=count - h,
        G_comb=min(x, y) - u,
        M_H=u,
        M_R=w,
        H_residual=h - u,
        R_residual=r - w,
        regret=u - sum(min(v[:2]) for v in rows.values()),
        n=len(rows),
        L=sum(route[f] == "L" for f in rows),
    )


def primary(rows):
    bound(rows, independent(), "E023")
    sums = [[0] * 4 for _ in range(8)]
    for x in rows:
        sums[x["session"] - 1][ARMS.index(x["role"])] += x["price"]
    return pool([[Q(y, 2) for y in t] for t in sums])


def detail(rows, units, steps, errors):
    result = primary(rows)
    pair = population()
    h = forecast()["tables"]["H"]
    group = {f: tuple(x[k] for x in v for k in ("d", "v")) for f, v in pair.items()}
    data = {(z["session"], z["flow"], z["mirror"], z["role"]): z["price"] for z in rows}

    def panel(ss=range(1, 9), ns=(0, 1), fs=pair):
        return {f: [mean(data[s, f, n, a] for s in ss for n in ns) for a in ARMS] for f in fs}

    def evaluate(values):
        return mechanisms(values, h, group)

    def part(fs):
        return evaluate({f: avg[f] for f in fs})

    avg = panel()
    main = evaluate(avg)
    check(all(main[k] == v for k, v in result.items() if k not in ("within", "bias")), "pooled")
    main.update(result)
    main["status"], main["increment"] = gate(main, errors)
    groups = {}
    for g in sorted(set(group.values())):
        fs = [f for f in avg if group[f] == g]
        groups[str(g)] = dict(part(fs), flows=fs, p=sum(pair[f][1]["t"] - pair[f][0]["t"] for f in fs))
    more = {}
    for k in ("single", "length", "padding"):
        by = defaultdict(list)
        for f, t in pair.items():
            feature = tuple(
                x["heads"] - x["length"] - x["selected"] if k == "padding" else x[k] for x in t
            )
            by[str(group[f] + feature)].append(f)
        more[k] = {a: b for a, b in by.items() if len({h[f] for f in b}) > 1}
    flows = {}
    for f, c in avg.items():
        i, l = pair[f]
        p = l["t"] - i["t"]
        diff = c[1] - c[0]
        base = c[h[f] == "L"]
        flows[f] = dict(
            C=c,
            P=p,
            H=h[f],
            actual=diff,
            sign=(diff > 0) - (diff < 0),
            error_ns=diff - p * mean(units[f]),
            result=direction(p, diff),
            loss=base - min(c[:2]),
            residual=c[2] - base,
            opposite=c[3] - c[h[f] != "L"],
        )
    shifts = {}
    for subset in ((), ("D1",), ("V",), ("other",), ("D1", "V"), ("D1", "V", "other")):
        values = {}
        for f, twins in pair.items():

            def estimate(a):
                v = pair[f][forecast()["tables"][a][f] == "L"]
                actual = steps[f, a]
                return sum(
                    mean(actual[k]) if k in subset else mean(units[f]) * v[key] if key else 0
                    for k, key in (("D1", "d_fee"), ("V", "v_fee"), ("other", None))
                )

            values[f] = [estimate(a) for a in ARMS]
        x = evaluate(values)
        shifts["+".join(subset) or "P"] = dict(x, deltas={f: z[1] - z[0] for f, z in values.items()})
    check(shifts["D1+V+other"]["C"] == main["C"], "replacement closure")
    src = {
        f"N0{n}{c}": [f for f in avg if f[j] == str(n)]
        for j, c in enumerate("ABCD")
        for n in range(1, 9)
    }
    sessions = {s: evaluate(panel([s])) for s in range(1, 9)}
    return dict(
        main=main,
        sessions=sessions,
        all_positive=all(z["G"] > 0 for z in sessions.values()),
        halves={n: evaluate(panel(ns=[n])) for n in [0, 1]},
        split={str([s, n]): evaluate(panel([s], [n])) for s in sessions for n in [0, 1]},
        counts=groups,
        mixed=more,
        shifts=shifts,
        flows=flows,
        hits=dict(Counter(x["result"] for x in flows.values())),
        contributions={q: part([f for f in avg if h[f] == q]) for q in ("IT", "L")},
        omit_session={s: evaluate(panel(set(sessions) - {s})) for s in sessions},
        omit_flow={f: part(set(avg) - {f}) for f in avg},
        omit_source={k: dict(part(set(avg) - set(fs)), exposure=len(fs)) for k, fs in src.items()},
    )
