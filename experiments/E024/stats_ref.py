"""Standard library reference. Alternative sums over raw windows and group mixtures."""

from fractions import Fraction as R
from collections import defaultdict
from experiments.E023.integrity import check


def pool(matrix):
    names = "ILHCTQ"
    n = len(matrix)
    check(
        n > 0
        and all(
            len(r) == len(names) and all(type(t) in (int, R) and t >= 0 for t in r) for r in matrix
        ),
        "input",
    )
    sums = [sum(r[j] for r in matrix) for j in range(6)]
    win = min(sums[j] for j in range(4))
    local = sum(min(r[:4]) for r in matrix)
    return dict(
        fixed=[names[j] for j in range(4) if sums[j] == win],
        W=[R(v, n) for v in sums],
        G=R(win - sums[4], n),
        bias=R(win - local, n),
        within=R(local - sums[4], n),
        relative=R(win - sums[4], win) if win else None,
    )


def swap(w, a, d):
    delta = R(d, 12)
    return min(w[j] - w[4] + delta * ((a == name) - (a == "T")) for j, name in enumerate("ILHC"))


def benefit(gaps, selection):
    picked = [v for v, take in zip(gaps, selection, strict=True) if take]
    return sum(picked) - R(len(picked) * sum(gaps), len(gaps))


def study(data, groups):
    arms = "ILHCTQ"
    sessions = sorted({i for i, _, _ in data})
    sums = defaultdict(int)
    fixed = defaultdict(int)
    units = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    by_group = defaultdict(list)
    for f, g in groups.items():
        by_group[g].append(f)
    check(len(data) == len(groups) * 12 and len(sessions) == 6, "size")
    for (i, f, n), row in data.items():
        route = {a: {"IT": "I", "L": "L"}[row[a][0]] for a in arms}
        check(all(row[a][0] == data[i, f, 1 - n][a][0] for a in arms), "route")
        value = {a: row[a][1] for a in arms}
        for a, v in value.items():
            sums[i, n, a] += v
            if a in "IL":
                fixed[f, a] += v
            if a == "T":
                continue
            equal = route[a] == route["T"]
            for name in ["all", f"flow/{f}", f"session/{i}", "group/" + groups[f]]:
                j = units[a][name]
                j["total"] += v - value["T"]
                j["same"] += (v - value["T"]) * equal
                j["diff"] += (v - value["T"]) * (not equal)
                j["combo"] += value[route[a]] - value[route["T"]]
                j["resX"] += v - value[route[a]]
                j["resT"] += value["T"] - value[route["T"]]
                j["same_n"] += int(n == 0 and equal)
                j["diff_n"] += int(n == 0 and not equal)
                j["T_IT"] += int(n == 0 and not equal and route["T"] == "I")
                j["X_IT"] += int(n == 0 and not equal and route[a] == "I")
    for d in units.values():
        for name, entry in d.items():
            for tag in ("total", "same", "diff", "combo", "resX", "resT"):
                entry[tag] = R(entry[tag], 2 if name.startswith("session/") else 12)

    def result(ids, ns=(0, 1)):
        return pool([[R(sum(sums[s, m, a] for m in ns), len(ns)) for a in arms] for s in ids])

    main = result(sessions)
    post = 0
    mix = 0
    details = {}
    quota = {"T": 0, "H": 0}
    for key, labels in by_group.items():
        cost = {a: sum(fixed[f, a] for f in labels) for a in "IL"}
        post += min(cost.values())
        delta = cost["L"] - cost["I"]
        b = {}
        for a in quota:
            choice = {f: data[sessions[0], f, 0][a][0][0] for f in labels}
            count = sum(k == "I" for k in choice.values())
            expected = cost["L"] - R(count * delta, len(labels))
            paid = sum(fixed[f, k] for f, k in choice.items())
            if a == "T":
                mix += paid
            b[a] = R(expected - paid, 12)
            quota[a] += b[a]
        details[key] = dict(B=b, gap=R(delta, 12), action="L" if delta <= 0 else "IT")
    return dict(
        main=main,
        single=[result([i]) for i in sessions],
        half=[result(sessions, [n]) for n in (0, 1)],
        omit=[result([s for s in sessions if s != i]) for i in sessions],
        contrast={k: v["all"] for k, v in units.items()},
        breakdown=units,
        B=quota,
        by_count=details,
        posthoc=dict(total=R(post, 12), vs_run=R(post, 12) - main["W"][4], vs_combo=R(post - mix, 12)),
    )


def gate(x, errors, replaced):
    wrong = {k for k, v in errors.items() if v}
    output = wrong.isdisjoint({"visited", "output"})
    route = wrong.isdisjoint({"id", "selection", "key"})
    ok = route and output
    pos = x["main"]["G"] > 0 and ok
    mech = {}
    for k in ("C", "H"):
        c = x["contrast"][k]
        mech[k] = ok and min(c["total"], c["diff"], c["combo"]) > 0
    mech["quota"] = ok and min(x["contrast"]["Q"]["total"], x["B"]["T"]) > 0
    full = pos and all(mech.values())
    stable = (
        full
        and min(v["G"] for v in x["omit"] + x["half"]) > 0
        and replaced["zero"] + replaced["flip"] == 0
    )
    return dict(
        output=output,
        route=route,
        valid=ok,
        strict=ok and wrong.isdisjoint({"ppm", "q"}),
        positive=pos,
        mechanism=mech,
        combined=full,
        stable=stable,
    )
