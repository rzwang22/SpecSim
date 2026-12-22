"""Reconstruct exact decision, wall, request, attribution and intervention tables (stdlib only)."""

from itertools import product
from fractions import Fraction as Q
from collections import defaultdict
from functools import cache
from pathlib import Path
import sys
from .oracle import (
    A,
    FOUR,
    N,
    ROOT,
    check,
    same,
    raw,
    read,
    one,
    mapping,
    prices,
    interval,
    diagnosis,
    simulated,
    decode,
)
from experiments.E019.reference import TIERS

KEY = "edd8d1dd1fb18bc3813a13f7472bf647b170d4736475a2323221431d3867baea"


def sign(x):
    return (x > 0) - (x < 0)


def mean(values):
    data = list(values)
    return sum(data, Q()) / len(data)


def text(v):
    if isinstance(v, Q):
        return str(v)
    if isinstance(v, (list, tuple)):
        return [text(x) for x in v]
    if isinstance(v, dict):
        return {k: text(x) for k, x in v.items()}
    return v


def match(x, y, path):
    if isinstance(y, dict) and isinstance(x, dict):
        check(set(x) == set(y), (path, list(x.keys() ^ y.keys())))
        for k, v in y.items():
            match(x[k], v, path + "/" + str(k))
    elif type(y) is list and type(x) is list:
        check(len(y) == len(x), (path, "length"))
        for j, v in enumerate(y):
            match(x[j], v, path + "/" + str(j))
    else:
        check(type(x) == type(y) and x == y, (path, str(x)[:100], str(y)[:100]))


def result(seq, n=8):
    av = {a: mean(c[a] for c in seq) for a in FOUR}
    alt = {a: av[a] - av["H"] for a in A}
    best = min(alt["IT"], alt["L"])
    blocks = mean(min(c["IT"], c["L"]) - c["H"] for c in seq)
    return dict(
        mean=av,
        versus=alt,
        fixed=[a for a in A[1:] if alt[a] == best],
        G=best,
        relative=best / (av["H"] + best) if av["H"] + best else None,
        three=min(alt.values()),
        block_mean=blocks,
        oracle_gap=best - blocks,
        tie_fee=best / n if best >= 0 else None,
    )


def person(x, i):
    j = ord(i[-1]) - 65
    den = x["den"]

    def rel(t):
        return Q(5000 * (t - x["origin"]), den) - (0, 0, 6000, 11000)[j]

    t = list(map(rel, x["delivery"][i]))

    def slo(a, b):
        loss = [max(0, v - (a + k * b)) for k, v in enumerate(t)]
        early = next((k + 1 for k, v in enumerate(loss) if v), None)
        return dict(first=early, state="late" if early else "pass", late=loss)

    return dict(
        wait=rel(x["admit"][i]),
        ttft=t[0],
        response=t[-1],
        times=t,
        equal=slo(14000, 6000),
        tiered=slo(*TIERS[j]),
    )


def pool(people):
    values = {}
    for a, rows in people.items():
        n = len(rows)
        values[a] = v = dict(n=n)
        for field in ("wait", "ttft", "response"):
            xs = sorted(p[field] for p in rows.values())
            v[field] = [mean(xs), xs[(19 * n + 19) // 20 - 1], xs[-1]]
        for k in ("tiered", "equal"):
            late = [z for p in rows.values() for z in p[k]["late"]]
            v[k] = dict(
                pass_n=sum(p[k]["first"] is None for p in rows.values()),
                positions=len(late),
                late_n=sum(map(bool, late)),
                late_sum=sum(late),
                peak=max(late),
            )
    return values


def paired(people):
    h = people["H"]
    change = {}
    for a in A:
        b = people[a]
        change[a] = row = {}
        for m in ("wait", "response", "ttft"):
            neg = sorted(i for i in b if b[i][m] > h[i][m])
            pos = sorted(i for i in b if b[i][m] < h[i][m])
            high = max((h[i][m] - b[i][m] for i in pos), default=0)
            row[m] = dict(
                better=neg, worse=pos, harm=high, worst=[i for i in pos if h[i][m] - b[i][m] == high]
            )
        for m in ("tiered", "equal"):
            row[m] = dict(
                rescue=sorted(i for i in b if b[i][m]["first"] and not h[i][m]["first"]),
                harm=sorted(i for i in b if h[i][m]["first"] and not b[i][m]["first"]),
            )
    return change


def forecasts(cost):
    output = {}
    for k, row in prices().items():
        for subset in (A, A[1:]):
            scores = []
            for f in N:
                v = cost[f]
                a = min(subset, key=row[f].get)
                low = min(v[k] for k in subset)
                opt = [k for k in subset if v[k] == low]
                diff = v[a] - low
                hit = sign(row[f]["IT"] - row[f]["L"]) == sign(v["IT"] - v["L"])
                scores.append(
                    dict(
                        pick=a,
                        loss=diff,
                        optimal=opt,
                        relative=diff / low if low else None,
                        it_l_sign_hits=int(hit),
                        arm_hits=int(a in opt),
                        sign_n=1,
                        arm_n=1,
                    )
                )
            output[k + "/" + str(len(subset))] = dict(
                scores=scores,
                sign_n=len(N),
                arm_n=len(N),
                **{
                    attr: sum(z[attr] for z in scores)
                    for attr in ["loss", "it_l_sign_hits", "arm_hits"]
                },
            )
    return output


def panel(z, rs):
    b = z["seed"]
    cash = {}
    people = {a: {} for a in FOUR}
    pos = []
    for j, (r, u) in enumerate(zip(z["runs"], rs)):
        x = r["body"]
        f, a, n = x["flow"], r["arm"], x["rep"]
        c = cash[f, a, n] = u["cost"]
        pos.append([f, a, n, j % 4, c["T"], c["entry"]])
        for i in x["delivery"]:
            people[a][f"{b}/{i}/{n}"] = person(x, i)
    costs = {
        a: {k: Q(sum(c[k] for (_, arm, _), c in cash.items() if arm == a), 2) for k in rs[0]["cost"]}
        for a in FOUR
    }
    C = {a: d["T"] for a, d in costs.items()}
    by = {}
    for f in N:
        pick = mapping()["two"][f]
        v = {a: Q(cash[f, a, 0]["T"] + cash[f, a, 1]["T"], 2) for a in FOUR}
        m = v[pick]

        def gaps(k):
            return [cash[f, "H", n][k] - cash[f, pick, n][k] for n in (0, 1)]

        by[f] = dict(
            v,
            choice=pick,
            M=m,
            M3=v[mapping()["three"][f]],
            IT_M=v["IT"] - m,
            H_M=v["H"] - m,
            pair=gaps("T"),
            entry_gap=mean(gaps("entry")),
        )
    m = sum(v["M"] for v in by.values())
    enum = []
    for j in range(256):

        def total(a):
            return sum(cash[f, a, (j >> (7 - i)) & 1]["T"] for i, f in enumerate(N))

        l, i, h = map(total, ["L", "IT", "H"])
        enum.append([i - l, i - h, l - h, min(i, l) - h])
    win = min(C["IT"], C["L"])
    return dict(
        seed=b,
        den=z["den"],
        C=C,
        components=costs,
        people=people,
        latency=pool(people),
        exchange=paired(people),
        per=by,
        position=pos,
        predictions=forecasts(by),
        enum=enum,
        M=m,
        M3=sum(v["M3"] for v in by.values()),
        G=win - C["H"],
        best_M=win - m,
        IT_M=C["IT"] - m,
        H_M=C["H"] - m,
        versus={a: C[a] - C["H"] for a in A},
    )


def counterfactual(z, rs, c, main):
    totals = {}
    times = {}
    target = []
    gap = []
    changes = []
    for x, r in zip(z["runs"], rs):
        base = (x["body"]["flow"], x["arm"], x["body"]["rep"])
        for (j, k, key, ns, *_), clock in zip(r["jobs"], x["forwards"], strict=True):
            ref = (*base, j, k, key)
            totals[ref] = ns
            times[ref] = interval(clock)
            if key == KEY:
                target.append([*base, j, k, ns, times[ref]])
    for ref, t in totals.items():
        f, a, n, j, k, key = ref
        other = (f, a, 1 - n, j, k, key)
        if other not in totals:
            gap.append(list(ref))
            continue
        u = totals[other]
        d = Q(u - t, 2)
        row = [*ref, t, u, times[ref], d]
        for costs, weight in [(c, 1), (main, 12)]:
            l, i = (
                costs[x] - costs["H"] + (int(a == x) - int(a == "H")) * d / weight for x in ["L", "IT"]
            )
            row.extend([l if costs["L"] <= costs["IT"] else i, min(i, l)])
        changes.append(row)
    return dict(missing=gap, changes=changes), target


@cache
def regenerate():
    details = [panel(z, rs) for z, rs in raw()]
    seq = [d["C"] for d in details]
    p = result(seq)
    sessions = [result(seq[j : j + 6]) for j in (0, 6)]
    leave = [result([v for i, v in enumerate(seq) if i != j]) for j in range(12)]
    subset = {
        f: result([{a: sum(d["per"][g][a] for g in N if g != f) for a in FOUR} for d in details], 7)
        for f in N
    }
    people = {a: {i: x for d in details for i, x in d["people"][a].items()} for a in FOUR}
    order = defaultdict(list)
    tsv = ["block den A L IT H G IT-H L-H A-H M H-M IT-M M3".split()]
    table = []
    tests = []
    for d, (z, rs) in zip(details, raw()):
        c = d["C"]
        for _, a, n, j, t, _ in d["position"]:
            order[f"{a}/{n}/{j}"].append(t)
        alt, target = counterfactual(z, rs, c, p["mean"])
        tests.append(alt)
        impacts = alt["changes"]
        m = d["M"]
        tsv.append(
            [
                d["seed"],
                d["den"],
                *[c[a] for a in FOUR],
                d["G"],
                *[c[a] - c["H"] for a in ["IT", "L", "A"]],
                m,
                c["H"] - m,
                c["IT"] - m,
                d["M3"],
            ]
        )
        limits = [
            [min(col), max(col), *[sum(sign(v) == s for v in col) for s in (1, 0, -1)]]
            for col in zip(*d["enum"])
        ]
        record = {k: d[k] for k in "seed den C G versus M M3 IT_M H_M best_M".split()}
        base = [d["G"], d["G"], p["G"], p["G"]]
        table.append(
            dict(
                record,
                target=target,
                changes=len(impacts),
                missing=len(alt["missing"]),
                ranges=limits,
                flips=[sum(sign(x[j]) != sign(g) for x in impacts) for j, g in enumerate(base, 10)],
                largest=max(impacts, key=lambda x: abs(x[6] - x[7]), default=None),
                slowest=max(impacts, key=lambda x: x[6], default=None),
            )
        )
    g = [d["G"] for d in details]
    direction = sign(p["G"])

    def agree(vals):
        return all(sign(x) == direction != 0 for x in vals)

    dev = {k: mean(d[k] for d in details) for k in ("M", "M3", "best_M", "H_M", "IT_M")}
    dev["fixed_M"] = p["G"] + dev["H_M"]
    status = diagnosis()
    head = dict(
        primary=p,
        sessions=sessions,
        leave_block=leave,
        leave_flow=subset,
        overall=pool(people),
        order={k: [len(v), mean(v)] for k, v in order.items()},
        decomposition=dev,
        entry={a: mean(d["components"][a]["entry"] for d in details) / 8 for a in FOUR},
        table=table,
    )
    if status["status"] == "comparable":
        head.update(
            state="complete",
            sign=direction,
            sessions_agree=agree(v["G"] for v in sessions),
            blocks_agree=agree(g),
            signs=[sum(sign(x) == s for x in g) for s in (1, 0, -1)],
            best=max(g),
            worst=min(g),
        )
    else:
        head["state"] = status["status"]
    return (
        text(head),
        "".join("\t".join(map(str, r)) + "\n" for r in tsv),
        text(details),
        text(tests),
        status,
    )


def table(z, tsv, details):
    a, b, c, _, _ = regenerate()
    match(z, a, "summary")
    check(b == tsv, "blocks header/data")
    match(details, c, "detail")


def audit(src):
    simulated(src)
    table(
        decode((src / "summary.json").read_text()),
        (src / "blocks.tsv").read_text(),
        read(src / "detail.gz"),
    )
    _, _, _, impact, status = regenerate()
    match(read(src / "impact.gz"), impact, "impact")
    same(one(src / "status.gz"), status, "diagnostics")
    print(
        "CPU",
        len(raw()),
        sum(len(z["runs"]) for z, _ in raw()),
        sum(len(r["jobs"]) for _, rows in raw() for r in rows),
        status["status"],
        status["counts"],
    )


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
