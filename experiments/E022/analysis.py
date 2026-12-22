"""Prespecified paired estimands. Every time is in raw ns except request metrics in ticks."""

from collections import defaultdict, Counter
from fractions import Fraction as Q
from .format import N, ARMS, require
from .finite import mechanism, mean, fixed


def contrasts(costs, tables):
    require(
        set(costs) == set(N)
        and all(
            set(row) == set(ARMS) and all(type(t) in (int, Q) and t >= 0 for t in row.values())
            for row in costs.values()
        ),
        "panel",
    )
    c = {a: sum(x[a] for x in costs.values()) for a in ARMS}

    def compose(a):
        return sum(row["L" if tables[a][f] == "L" else "I"] for f, row in costs.items())

    h, q = compose("H"), compose("Q")
    delta = {f: r["Q"] - r["H"] for f, r in costs.items()}
    group = defaultdict(list)
    for f in N:
        group[tables["H"][f] + "/" + tables["Q"][f]].append(delta[f])
    d = sum(sum(vals) for x, vals in group.items() if len(set(x.split("/"))) == 2)
    j = c["Q"] - c["H"]
    a = mechanism(j - d, d, q - h, Q(3 * c["L"] + 5 * c["I"], 8) - h)
    require(sum(delta.values()) == j == a["D"] + a["K_D"] + a["J_K"], "identity")
    return dict(
        a,
        C=c,
        M_H=h,
        M_Q=q,
        relative=Q(j, c["Q"]) if c["Q"] else None,
        flow=delta,
        direction={k: [len(v), sum(v)] for k, v in group.items()},
    )


def verdict(blocks, comparable):
    if len(blocks) != 56:
        return dict(status="incomplete")
    if not comparable:
        return dict(status="incomparable")
    c = {a: mean(r["C"][a] for r in blocks) for a in ARMS}
    q = mechanism(*(mean(b[k] for b in blocks) for k in ("J_same", "J_diff", "K", "D")))
    j = q["J"]
    require(j == c["Q"] - c["H"] == q["D"] + q["K_D"] + q["J_K"], "cross-block")
    g, oracle = fixed([(r["C"]["L"], r["C"]["I"], r["C"]["H"]) for r in blocks])
    values = [r["J"] for r in blocks]
    sessions = [mean(values[n : n + 8]) for n in range(0, 56, 8)]
    directions = {}
    for k in ("L/L", "IT/IT", "L/IT", "IT/L"):
        m, t = map(sum, zip(*(b["direction"].get(k, [0, 0]) for b in blocks)))
        directions[k] = dict(n=m, contribution=Q(t, 56), unit=Q(t, m))
    n = directions["L/IT"]["n"] + directions["IT/L"]["n"]
    require(n == 210 and directions["L/IT"]["n"] == 105, "quota")
    return dict(
        q,
        status="complete",
        C=c,
        G=g,
        fixed=[a for a in "IL" if c[a] == c["H"] + g],
        block_best=oracle,
        bias=g - oracle,
        relative=j / c["Q"] if c["Q"] else None,
        consistent=min(sessions) > 0 or max(sessions) < 0,
        sessions=sessions,
        wins=[sum(v > 0 for v in values), values.count(0), sum(v < 0 for v in values)],
        worst=[22001 + idx for idx, v in enumerate(values) if v == min(values)],
        minimum=min(values),
        omit_session=[(7 * j - v) / 6 for v in sessions],
        omit_flow={f: j - mean(b["flow"][f] for b in blocks) for f in N},
        directions=directions,
        same_unit=q["J_same"] * 56 / 238,
        diff_unit=q["J_diff"] * 56 / n,
    )


def effect(a, old, twin, blocks=1):
    return Q((twin - old) * {"I": 0, "L": 0, "H": -1, "Q": 1}[a], 2 * blocks)


def deadline(seq, first, period):
    delays = [max(0, x - first - j * period) for j, x in enumerate(seq)]
    return dict(
        first=next((j for j, d in enumerate(delays, 1) if d), None),
        late=sum(d > 0 for d in delays),
        peak=max(delays),
    )


def person(x, i):
    j = "ABCD".index(i[-1])

    def tick(t):
        return Q((t - x["origin"]) * 5000, x["den"]) - (0, 0, 6000, 11000)[j]

    times = list(map(tick, x["delivery"][i]))
    return dict(
        wait=tick(x["admit"][i]),
        ttft=times[0],
        response=times[-1],
        delivery=times,
        equal=deadline(times, 14000, 6000),
        tiered=deadline(times, *[(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)][j]),
    )


def counts(seq):
    return [sum(v < 0 for v in seq), seq.count(0), sum(v > 0 for v in seq)]


def harms(rows):
    # Rows are matched by block, person and mirror half before grouping.
    def detail(rows):
        d = {"n": len(rows)}
        for k in ("wait", "ttft", "response"):
            gaps = [h[k] - alt[k] for uid, h, alt in rows]
            high = max(gaps)
            d[k] = dict(counts=counts(gaps), mean=mean(gaps), max=high, worst=rows[gaps.index(high)][0])
        for k in ("tiered", "equal"):
            new = [(h[k]["peak"], uid) for uid, h, p in rows if h[k]["late"] and not p[k]["late"]]
            rescue = sum(bool(p[k]["late"]) and not h[k]["late"] for uid, h, p in rows)
            d[k] = dict(
                new=len(new),
                rescue=rescue,
                worst_new=max(new, default=None),
                late=[sum(r[j][k]["late"] for r in rows) for j in [1, 2]],
                peak=[max(r[j][k]["peak"] for r in rows) for j in [1, 2]],
                change=counts([h[k]["late"] - p[k]["late"] for uid, h, p in rows]),
            )
        return d

    groups = defaultdict(list)
    for uid, roles in rows:
        for a in "QIL":
            h, p = roles["H"], roles[a]
            for k in ("all", "same" if h[0] == p[0] else "diff", uid[1]):
                groups[a + "/" + k].append((uid, h[1], p[1]))
    by = {k: detail(g) for k, g in groups.items()}
    people = {}
    for a in "QIL":
        d = [by[a + "/" + f + i] for f in N for i in "ABCD"]
        people[a] = {k: counts([r[k]["mean"] for r in d]) for k in ("wait", "ttft", "response")}
        for k in ("equal", "tiered"):
            people[a][k] = {
                u: [
                    key.split("/")[1]
                    for key, v in by.items()
                    if key.startswith(a + "/N") and v[k][u] > 0
                ]
                for u in ("new", "rescue")
            }
    return dict(occurrences=by, unique=people)
