"""Independent expanded-repeat accounting. All decisions use the declared priority list."""

from fractions import Fraction
from itertools import combinations, combinations_with_replacement, product
from collections import Counter
from functools import lru_cache
from .reference import A, S, OLD, check, same, name, rows, unique


def stable(delta):
    check(len(delta) == 3, "all blocks required")
    if max(delta) < 0:
        return "IT"
    if min(delta) > 0:
        return "L"
    if not any(delta):
        return "tie"
    return "uncertain"


@lru_cache(200000)
def ratio(x, n):
    return str(Fraction(x, n)) if n else None


def loss(x, n, den):
    return [x, ratio(x, n), ratio(x, den)]


def verdict(u, v, w):
    w = unique(w.items() if isinstance(w, dict) else w)
    check(u.keys() == v.keys() and w.keys() <= u.keys(), "coverage")
    check(all(type(n) is int and n >= 0 for n in w.values()) and any(w.values()), "multiplicity")
    keys = [f for f, n in w.items() for _ in range(n)]
    arms = tuple(a for a in A if a in u[keys[0]])
    check(all(set(d) == set(arms) for col in (u, v) for d in col.values()), "arms")

    def winners(d):
        return [r for r in arms if d[r] == min(d.values())]

    p, r = [{a: sum(col[i][a] for i in keys) for a in arms} for col in (u, v)]
    pick = winners(p)[0]
    floor = sum(min(v[i].values()) for i in keys)
    indiv = sum(v[i][winners(u[i])[0]] for i in keys)
    overall = min(r.values())
    z = {}
    for i in keys:
        z[i] = [winners(u[i]), winners(v[i]), w[i] * (v[i][winners(u[i])[0]] - min(v[i].values()))]
    return dict(
        choice=pick,
        P=p,
        R=r,
        ties=winners(p),
        optimal=winners(r),
        by_flow=z,
        uniform=loss(r[pick] - overall, len(keys), overall),
        individual=loss(indiv - floor, len(keys), floor),
        space=loss(overall - floor, len(keys), floor),
        total=loss(r[pick] - floor, len(keys), floor),
    )


def objective_check(u, v, w, z):
    same(z, verdict(u, v, w), "deployment")


def stats(x):
    if any(q["state"] not in ("pass", "late") or q["response"] is None for q in x["people"].values()):
        raise ValueError("complete requests required")
    p = x["people"].values()
    return [
        x["ticks"],
        sum(y["ttft"] for y in p),
        sum(y["response"] for y in p),
        sum(max(y["late"]) == 0 for y in p),
        sum(max(y["tiered"]["late"]) == 0 for y in p),
    ]


def combine(group):
    n = len(group)
    values = list(map(sum, zip(*(g[0] for g in group))))
    tails = [sorted(t for g in group for t in g[j])[(95 * 4 * n - 1) // 100] for j in (1, 2)]
    return dict(
        sums=values, means=[ratio(x, n if j == 0 else n * 4) for j, x in enumerate(values)], p95=tails
    )


def sample(x):
    return [stats(x)] + [[p[k] for p in x["people"].values()] for k in ("ttft", "response")]


def diff(x, y, jobs, left, right):
    person = {}
    for i, u in x["people"].items():
        v = y["people"][i]
        person[i] = [u[z] - v[z] for z in ("wait", "service", "ttft", "response")] + [
            int(any(b["late"])) - int(any(a["late"])) for a, b in [(u, v), (u["tiered"], v["tiered"])]
        ]
    cost = Counter()
    for case, sign in [(left, 1), (right, -1)]:
        for j, k, h, t, d in jobs[case]:
            cost[k, h] += sign * d
    n = max(x["rounds"], y["rounds"])
    return dict(
        delta=[a - b for a, b in zip(stats(x), stats(y))],
        people=person,
        first=next((j + 1 for j in range(n) if x["path"][j : j + 1] != y["path"][j : j + 1]), None),
        cost=[[k, h, c] for (k, h), c in sorted(cost.items()) if c],
        harm=[[sorted(i for i in person if person[i][k] == s) for s in (-1, 1)] for k in (4, 5)],
    )


def check_panel(rows_, cases, jobs, flows, blocks, t):
    totals, pairs, losses = rows_
    arms = A if len(blocks) > 1 and blocks[1] > 19000 else A[1:]
    u = unique(((b, t0, r), q) for b, t0, r, q in totals)
    w = unique(((b, t0, f, x, y), q) for b, t0, f, x, y, q in pairs)
    z = unique(((b, t0, n, j), q) for b, t0, n, j, q in losses)
    for b in blocks:
        for a in arms:
            same(
                u.pop((b, t, a), None),
                combine([sample(cases[name(f, a, b, t)]) for f in flows]),
                "people",
            )
        for f, x, y in product(flows, arms, arms):
            if (x, y) not in (("A", "L"), ("A", "IT"), ("IT", "L")):
                continue
            l, r = name(f, x, b, t), name(f, y, b, t)
            same(w.pop((b, t, f, x, y), None), diff(cases[l], cases[r], jobs, l, r), (l, r))
        for n, j in product(range(2, len(arms) + 1), range(3)):

            def times(h):
                return {f: {a: stats(cases[name(f, a, h, t)])[j] for a in A[-n:]} for f in flows}

            objective_check(times(0), times(b), dict.fromkeys(flows, 1), z.pop((b, t, n, j), None))
    check(not (u or w or z), "extra")


def combinations_check(folder, cases):
    w, c, summary = rows(folder / "weights.gz")
    a = unique(((q["domain"], q["tau"]), q) for q in summary)

    def delta(b, f, t):
        return cases[name(f, "IT", b, t)]["ticks"] - cases[name(f, "L", b, t)]["ticks"]

    for i, ids in enumerate(["12345678", "12345674", "1345"]):
        same(w[i], [ids, [sum(delta(b, S[int(j) - 1], 0) for j in ids) for b in OLD]], "resets")
    check(len(w) == 3 and len(c) == 4, "B size")
    for j, b in enumerate(OLD):
        q = Fraction(sum(delta(b, f, 0) for f in S), delta(b, "S08", 0) - delta(b, "S04", 0))
        same(c[j], [str(q), 0 <= q <= 1], "continuous")
    for t in (0, 750, 1700):
        v = [[[sample(cases[name(f, x, b, t)]) for f in S] for x in ("L", "IT")] for b in OLD]
        vec = [[r[0][0] - l[0][0] for l, r in zip(*col)] for col in v]
        for kind in ("set", "multiset", "move"):
            data = unique((tuple(x[0]), x[1:]) for x in rows(folder / f"{kind}-{t}.gz"))
            domain = {
                "set": (z for h in range(1, 9) for z in combinations(range(8), h)),
                "multiset": combinations_with_replacement(range(8), 8),
                "move": (
                    tuple(sorted([i for i in range(8) if i != j] + [k]))
                    for j in range(8)
                    for k in range(8)
                    if j != k
                ),
            }[kind]
            counts = [0] * 4
            ties = [0] * 4
            errors = [0] * 4
            worst = []
            tied = []
            for group in domain:
                key = tuple(group.count(i) for i in range(8))
                n = len(group)
                d = [sum(col[i] for i in group) for col in vec]
                rev = sum(vv * d[0] < 0 for vv in d[1:])
                counts[rev] += 1
                for j, y in enumerate(d):
                    ties[j] += y == 0
                comb = [[combine([arm[i] for i in group]) for arm in b] for b in v]
                vals = []
                for j in (1, 2, 3):
                    lo = min(h["sums"][0] for h in comb[j])
                    actual = comb[j][int(d[0] < 0)]["sums"][0]
                    oracle = sum(min(arm[i][0][0] for arm in v[j]) for i in group)
                    local = sum(v[j][int(vec[0][i] < 0)][i][0][0] for i in group)
                    vals.append(
                        [
                            loss(actual - lo, n, lo),
                            loss(local - oracle, n, oracle),
                            loss(lo - oracle, n, oracle),
                            loss(actual - oracle, n, oracle),
                        ]
                    )
                costs = [r[0][0] for r in vals]
                errors[sum(q != 0 for q in costs)] += 1
                if rev == 3:
                    worst.append([min(costs), list(key), d])
                if d[0] == 0:
                    tied.append([list(key), d, costs])
                value = data.pop(key, None)
                if value != [d, vals, comb]:
                    same(value, [d, vals, comb], key)
            check(not data, "extra weight")
            same(
                a.pop((kind, t)),
                dict(
                    domain=kind,
                    tau=t,
                    reverse=counts,
                    ties=ties,
                    nonzero=errors,
                    p_tie=sorted(tied),
                    worst=min(worst, key=lambda q: (-q[0], q[1])) if worst else [0],
                ),
                (kind, t),
            )
    check(not a, "weight domain")
