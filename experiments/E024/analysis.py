"""Prospective E024 estimands. Native ns, exact comparisons; never select Q as fixed."""

from collections import Counter, defaultdict
from fractions import Fraction as F
from experiments.E023.integrity import check

ARMS = "ILHCTQ"
OTHERS = "ILHCQ"


def mean(x):
    x = list(x)
    return F(sum(x), len(x))


def pool(samples):
    check(
        samples
        and all(len(v) == 6 and all(type(t) in (int, F) and t >= 0 for t in v) for v in samples),
        "samples",
    )
    w = list(map(mean, zip(*samples)))
    best = min(w[:4])
    gain = best - w[4]
    pre = mean(min(v[:4]) - v[4] for v in samples)
    return dict(
        W=w,
        fixed=[a for a, t in zip(ARMS[:4], w) if t == best],
        G=gain,
        within=pre,
        bias=gain - pre,
        relative=gain / best if best else None,
    )


def swap(w, arm, delta):
    row = w.copy()
    row[ARMS.index(arm)] += F(delta, 12)
    return min(row[:4]) - row[4]


def benefit(gaps, picks):
    p = mean(picks)
    return sum((int(v) - p) * d for v, d in zip(picks, gaps, strict=True))


def collapse(rows, n):
    acc = Counter()
    for x in rows:
        acc.update(x)
    return {k: F(v, n) if k not in ("same_n", "diff_n", "X_IT", "T_IT") else v for k, v in acc.items()}


def study(p, groups):
    # p[(session, flow, mirror)][role] = (chosen, wall)
    ss = sorted({s for s, f, n in p})
    check(len(ss) == 6 and len(p) == 12 * len(groups), "panel size")
    flows = sorted(groups)

    def totals(s, both):
        return [sum(mean(p[s, f, m][a][1] for m in both) for f in flows) for a in ARMS]

    sessions = [totals(s, (0, 1)) for s in ss]
    main = pool(sessions)
    halves = [pool([totals(s, [n]) for s in ss]) for n in (0, 1)]
    single = [pool([row]) for row in sessions]
    omit = [pool(sessions[:k] + sessions[k + 1 :]) for k in range(6)]
    bins = defaultdict(list)
    average = defaultdict(dict)
    for f in flows:
        bins[groups[f]].append(f)
        average[f] = {a: mean(p[s, f, m][a][1] for s in ss for m in range(2)) for a in ("I", "L")}
    tab = defaultdict(lambda: defaultdict(list))
    diffs = {}
    for s in ss:
        for f in flows:
            arms = p[s, f, 0]

            def price(a):
                return mean(p[s, f, n][a][1] for n in range(2))

            def mixed(a):
                check(arms[a][0] in ("IT", "L") and arms[a][0] == p[s, f, 1][a][0], "action")
                return price(arms[a][0][0])

            t = price("T")
            mt = mixed("T")
            for a in OTHERS:
                x = price(a)
                mx = mixed(a)
                different = arms[a][0] != arms["T"][0]
                st = dict(
                    total=x - t,
                    same=(x - t) if not different else 0,
                    diff=x - t if different else 0,
                    combo=mx - mt,
                    resX=x - mx,
                    resT=t - mt,
                    same_n=int(not different),
                    diff_n=int(different),
                    X_IT=int(different and arms[a][0] == "IT"),
                    T_IT=int(different and arms["T"][0] == "IT"),
                )
                check(
                    st["total"] == st["combo"] + st["resX"] - st["resT"]
                    and (different or not st["combo"]),
                    "decomposition",
                )
                for k in ("all", "session/" + str(s), "flow/" + f, "group/" + groups[f]):
                    tab[a][k].append(st)
    for a, parts in tab.items():
        diffs[a] = {k: collapse(v, 1 if k.startswith("session/") else 6) for k, v in parts.items()}
        check(diffs[a]["all"]["total"] == main["W"][ARMS.index(a)] - main["W"][4], "paired gain")
    B = Counter()
    ceiling = 0
    detail = {}
    for k, labels in sorted(bins.items()):
        gap = [average[f]["L"] - average[f]["I"] for f in labels]
        d = sum(gap)
        savings = {}
        for a in "TH":
            savings[a] = benefit(gap, [p[ss[0], f, 0][a][0] == "IT" for f in labels])
            B[a] += savings[a]
        ceiling += sum(average[f]["L"] for f in labels) - max(d, 0)
        detail[k] = dict(B=savings, gap=d, action="IT" if d > 0 else "L")
    res = diffs["L"]["all"]["resT"]
    return dict(
        main=main,
        single=single,
        half=halves,
        omit=omit,
        contrast={a: v["all"] for a, v in diffs.items()},
        breakdown=diffs,
        B=dict(B),
        by_count=detail,
        posthoc=dict(
            total=ceiling, vs_run=ceiling - main["W"][4], vs_combo=ceiling - main["W"][4] + res
        ),
    )


def gate(x, errors, replaced):
    output = not any(errors.get(k) for k in ("visited", "output"))
    route = not any(errors.get(k) for k in ("id", "key", "selection"))
    valid = output and route
    positive = valid and x["main"]["G"] > 0
    c = x["contrast"]
    mech = {a: valid and all(c[a][i] > 0 for i in ("total", "diff", "combo")) for a in "HC"}
    mech["quota"] = valid and c["Q"]["total"] > 0 and x["B"]["T"] > 0
    combined = positive and all(mech.values())
    stable = (
        combined
        and all(z["G"] > 0 for z in x["half"] + x["omit"])
        and not (replaced["flip"] or replaced["zero"])
    )
    return dict(
        valid=valid,
        output=output,
        route=route,
        strict=valid and not (errors.get("ppm") or errors.get("q")),
        positive=positive,
        mechanism=mech,
        combined=combined,
        stable=stable,
    )
