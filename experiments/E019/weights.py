"""Repeated resets, disjoint counting domains and common-replicate noise probes."""

from collections import defaultdict
from fractions import Fraction
from itertools import combinations, product
from functools import cache
from pathlib import Path
from statistics import median
import sys
from experiments.E018.bench import work, round_price
from experiments.E018.snapshot import expand
from experiments.E013.work import FLOWS, save, read
from .engine import OLD, TAU, DATA, Book, label, old_prices, frozen, starts, trial
from .loss import aggregate, objective


def domain_of(kind):
    def fill(n, left):
        if n == 1:
            yield (left,)
        else:
            for k in range(left + 1):
                for rest in fill(n - 1, left - k):
                    yield (k, *rest)

    if kind == "set":
        yield from (x for x in product(range(2), repeat=8) if sum(x))
    elif kind == "multiset":
        yield from fill(8, 8)
    elif kind == "move":
        for i, j in product(range(8), repeat=2):
            if i != j:
                yield tuple(1 + (n == j) - (n == i) for n in range(8))
    else:
        raise ValueError("domain")


@cache
def seeds():
    out = {}
    for f, r, b in product(FLOWS, ("IT", "L"), OLD):
        raw, z = trial(f, r, b, 0, old_prices().get(b))
        out[f, r, b] = z, starts(raw)
    return out


def column(cases, t):
    if cases is None:
        return [
            [
                (z["ticks"] + z["switches"] * t) - (l["ticks"] + l["switches"] * t)
                for f in FLOWS
                for z, l in [(seeds()[f, "IT", b][0], seeds()[f, "L", b][0])]
            ]
            for b in OLD
        ]
    return [
        [cases[label(f, "IT", b, t)]["ticks"] - cases[label(f, "L", b, t)]["ticks"] for f in FLOWS]
        for b in OLD
    ]


def study(kind, t, cases=None, out=None):
    matrix = column(cases, t)
    counts = [0] * 4
    ties = [0] * 4
    errors = [0] * 4
    worst = [0]
    tied = []
    rows = []
    if cases:
        data = [{a: {f: cases[label(f, a, b, t)] for f in FLOWS} for a in ("L", "IT")} for b in OLD]
        times = [{f: {a: v[a][f]["ticks"] for a in v} for f in FLOWS} for v in data]
    for w in domain_of(kind):
        d = [sum(x * y for x, y in zip(c, w)) for c in matrix]
        n = sum(a * d[0] < 0 for a in d[1:])
        counts[n] += 1
        costs = [max(0, -v if d[0] >= 0 else v) for v in d[1:]]
        errors[sum(c > 0 for c in costs)] += 1
        for i, v in enumerate(d):
            ties[i] += int(v == 0)
        if not d[0]:
            tied.append([w, d, costs])
        if n == 3 and min(costs) > worst[0]:
            worst = [min(costs), w, d]
        if out:
            weights = dict(zip(FLOWS, w))

            def evaluate(i):
                z = objective(times[0], times[i], weights)
                return [z[a] for a in ("uniform", "individual", "space", "total")]

            rows.append(
                [
                    w,
                    d,
                    [evaluate(i) for i in (1, 2, 3)],
                    [[aggregate(v[a], weights) for a in ("L", "IT")] for v in data],
                ]
            )
    if out:
        save(out / f"{kind}-{t}.gz", rows)
    return dict(domain=kind, tau=t, reverse=counts, ties=ties, nonzero=errors, worst=worst, p_tie=tied)


def perturb():
    w = work()
    raw = defaultdict(lambda: defaultdict(dict))
    for row in expand(DATA / "cpu.gz")["records"]:
        raw[row["block"]][row["name"]][row["rep"]] = row["ns"]["total"]
    out = []
    for b in OLD[1:]:

        def values(group):
            return {k: median(x[j] for j in group) for k, x in raw[b].items()}

        def scale(v):
            return median(v[k] for k in w["cal"])

        full = scale(values(range(5)))
        for n in (1, 3, 5):
            for reps in combinations(range(5), n):
                med = values(reps)
                for recal in (False, True):
                    den = scale(med) if recal else full
                    prices = {k: round_price(med[k], den) for k in w["keys"]}
                    delta = sw = 0
                    first = []
                    times = []
                    for f in FLOWS:
                        for a, factor in (("IT", 1), ("L", -1)):
                            x, jobs = seeds()[f, a, 0]
                            path, d, cross = frozen(x, jobs, prices, 0, "R")
                            t = path[-1][3] + path[-1][4]
                            times.append(t)
                            first.append(min(y[-1] for y in d.values()))
                            delta += factor * t
                            sw += factor * len(cross)
                    out.append(
                        dict(
                            block=b,
                            reps=reps,
                            recal=recal,
                            den=den,
                            delta=delta,
                            times=times,
                            first=min(first),
                            grid=[delta + sw * t for t in TAU],
                        )
                    )
    return out


def run(source, out):
    cases = dict(read(source / "cases.gz"))
    book = Book(out, old_prices())
    witnesses = []
    for j, ids in enumerate(("12345678", "12345674", "1345")):
        vector = []
        for b in OLD:
            total = 0
            for k, c in enumerate(ids):
                f = FLOWS[int(c) - 1]
                for a in ("L", "IT"):
                    x = book.add(f, a, b, 0, tag=f"reset{j}{k}")
                    if x != cases[label(f, a, b, 0)]:
                        raise ValueError("reset")
                    total += x["ticks"] * (1 if a == "IT" else -1)
            vector.append(total)
        witnesses.append([ids, vector])
    book.finish()
    print("resets", witnesses, flush=True)
    cross = []
    for row in column(cases, 0):
        x = Fraction(-sum(row), row[3] - row[7])
        cross.append([str(x), 0 <= x <= 1])
    print("x", cross)
    noise = perturb()
    save(out / "noise.gz", noise)
    for flag in (False, True):
        print(
            "recal",
            flag,
            [
                [
                    sum(
                        x["grid"][1] > 0
                        for x in noise
                        if len(x["reps"]) == n and x["recal"] == flag and x["block"] == b
                    )
                    for b in OLD[1:]
                ]
                for n in (1, 3, 5)
            ],
        )
    summary = []
    for t, kind in product(TAU, ("set", "multiset", "move")):
        s = study(kind, t, cases, out)
        summary.append(s)
        print(s, flush=True)
    save(out / "weights.gz", [witnesses, cross, summary])


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
