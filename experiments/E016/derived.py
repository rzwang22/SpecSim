"""Recompute the E016 derived artifacts without importing any exporter or simulator."""

from functools import cache
from fractions import Fraction
from statistics import median
from itertools import product
import json
from .reference import (
    derive,
    FLOWS,
    HOLD,
    BLOCKS,
    SIZE,
    Y,
    POOL,
    TIMING,
    band,
    bill,
    rows,
    subsets,
    pick,
    estimate,
    rates,
    rounded,
    check,
    same,
    unique,
)

TRAIN = tuple(f for f in FLOWS if f not in HOLD)


def choose():
    for f in FLOWS:
        key = ("2000", f, "equal", "U")
        u, cf, _ = derive(key)
        l = derive((*key[:-1], "L"))[0]
        for i in sorted(u["people"]):
            a, b = [r["people"][i]["response"] for r in (l, u)]
            if b <= a:
                continue
            for case, j, expanded, _, _ in cf:
                if expanded:
                    response = derive(key, flip=j)[0]["people"][i]["response"]
                    if response < b:
                        return [i, f"flip/{case}-{j}", a, b, response]


def pairs(stats):
    result = []
    for family in ["4902", "4000", "3000", "2000", "shape", *map(str, BLOCKS)]:
        for group, flows in [("训练", TRAIN), ("保留", HOLD)]:
            if family in map(str, BLOCKS) and flows == TRAIN:
                continue
            for (r, s), f, g in product(("UL", "LA", "FL", "UF"), flows, ("equal", "tiered")):
                a, b = (stats[f"{family}-{f}-{g}-{rule}"]["people"] for rule in (r, s))
                for i in sorted(a):
                    result.append(
                        [
                            family,
                            group,
                            f,
                            g,
                            r,
                            s,
                            i,
                            a[i]["ttft"] - b[i]["ttft"],
                            a[i]["response"] - b[i]["response"],
                            (a[i]["state"] == "pass") - (b[i]["state"] == "pass"),
                        ]
                    )
    return result


@cache
def scan():
    @cache
    def moves(active):
        root = {i: Y[i][:k] for i, k in active}
        pool = {
            (i, p): {x: q for x, q in POOL[i, p].items() if len(x) == len(p) + 1}
            for i, p in root.items()
        }
        result = []
        for option in subsets("tree_rate", list(root), root, {i: n for n, i in enumerate(root)}, pool):
            rows_v = [1 + sum(i == a for a, p, q in option) for i in root]
            v = bill(estimate(0), [SIZE[i] + n for i, n in active], rows_v)["ticks"]
            n = len(active) * 1000 + sum(q for i, p, q in option)
            dest = [
                (i, k + 1 + sum(a == i and Y[i].startswith(p) for a, p, q in option)) for i, k in active
            ]
            result.append((v, n, len(option), option, dest))
        return result

    def run(d, f):
        waiting = [(f + s, 0) for s in "ABCD"]
        t = 0
        while waiting:
            opts = moves(tuple(waiting[:2]))
            v, n, _, _, updated = min(opts, key=lambda x: (-Fraction(x[1], d + x[0]), x[0], x[2], x[3]))
            t += v + d
            waiting = [z for z in updated if z[1] < 12] + waiting[2:]
        return t

    return [[p, *[run(p, f) for f in FLOWS]] for p in range(1994, 2553)]


@cache
def fit_evidence(block):
    meta = {k: r["shape"] for k, r in rows(TIMING / "keys.gz") if k.startswith("train/")}
    normal = {
        k
        for c, j, a, k in rows(TIMING / "links.gz")
        if k in meta and a == "V" and meta[k]["m"] == 2 and "-ar_single#" in c
    }
    series = {k: [] for k in meta}
    for b in [block] if block else BLOCKS:
        for x in rows(TIMING / f"{b}.gz"):
            if x[0] in series:
                series[x[0]].append(x)
    duration = {k: Fraction(median(r[1] for r in rs)) for k, rs in series.items()}
    den = median(duration[k] for k in normal)
    v = {k: s for k, s in meta.items() if "/V/" in k}
    cells = []
    for m, b in product([1, 2], range(4)):
        by_count = [k for k, s in v.items() if s["m"] == m]
        exact = [k for k in by_count if band(v[k]["S"]) == b]
        group = exact or by_count or list(v)
        ns = median(duration[k] for k in group)
        price = ns * 5000 / den
        tick, src = estimate(block)[4 * (m - 1) + b]
        cells.append(
            dict(
                m=m,
                band=b,
                keys=len(group),
                ns=str(ns),
                raw=str(price),
                ticks=tick,
                source=src,
                empty=["bin", "member"][: ["bin", "member", "global"].index(src)],
                rounding_ticks=str(tick - price),
            )
        )
    evidence = dict(ar_keys=len(normal), denominator=str(den), training=len(v), cells=cells)
    base = []
    records = []
    for k, s in meta.items():
        if "/D/" not in k:
            continue
        group = series[k]
        a = median(r[3] for r in group)
        h = s["branch_lengths"]
        if s["m"] == 2 and len(h) == 4:
            base.append(
                [
                    int(duration[k]),
                    a,
                    median(r[8] for r in group),
                    median(r[1] - r[3] - r[8] for r in group),
                ]
            )
        records.append(("D1", s["m"], band(max(s["H"])), Fraction(a)))
        if h:
            records.append(("D2", len(h), band(max(h)), Fraction(median(r[1] - r[3] for r in group))))

    def table(changed=None):
        result = {}
        for stage, n in [("D1", 2), ("D2", 4)]:
            for m, b in product(range(1, n + 1), range(4)):
                for dims, via in [(3, "bin"), (2, "count"), (1, "global")]:
                    items = [
                        x[3] + 500000 * (x[:3] == changed)
                        for x in records
                        if x[:dims] == (stage, m, b)[:dims]
                    ]
                    if items:
                        break
                ns = median(items)
                result[f"{stage}/{m}/{b}"] = [len(items), str(ns), rounded(ns * 5000 / den), via]
        return result

    counts = [sum(r[0] == "D1" for r in records), len(base), sum(r[0] == "D2" for r in records)]
    info = dict(keys=counts, base=[median(x) for x in zip(*base)], V=evidence, cells=table())
    names = [HOLD[0] + x for x in "AB"]
    b = band(max(SIZE[i] for i in names))
    k = f"D1/2/{b}"
    new = table(("D1", 2, b))

    def peek(t):
        return [t, t, t, pick(tuple((i, 0) for i in names), "L", "shape", t)["T"]]

    isolation = dict(
        keys=sum(x[:3] == ("D1", 2, b) for x in records),
        cell=k,
        hold101=(len(BLOCKS) + 1) * len(HOLD) * 2 * 4,
        before=peek(info["cells"][k][2]),
        after=peek(new[k][2]),
        changed=[i for i in new if new[i][2] != info["cells"][i][2]],
    )
    return info, isolation


def errors():
    table = fit_evidence(0)[0]
    cells = table["cells"]
    den = Fraction(table["V"]["denominator"])
    t, a, *_ = table["base"]
    first = rounded(Fraction(4902 * a, t))
    meta = {k: s["shape"] for k, s in rows(TIMING / "keys.gz") if k.startswith("hold/D/")}
    series = {k: [] for k in meta}
    for b in BLOCKS:
        for r in rows(TIMING / f"{b}.gz"):
            if r[0] in meta:
                series[r[0]].append(r)
    answers = []
    for name in ("atomic", "split", "shape"):
        obs = {"total": []}
        for k, s in meta.items():
            h = s["branch_lengths"]
            a, b = first, 4902 - first
            if name == "shape":
                a = cells[f"D1/{s['m']}/{band(max(s['H']))}"][2]
                if h:
                    b = cells[f"D2/{len(h)}/{band(max(h))}"][2]
            if name != "atomic":
                obs.setdefault("D1", []).append((a, median(r[3] for r in series[k])))
                if h:
                    obs.setdefault("D2", []).append((b, median(r[1] - r[3] for r in series[k])))
            obs["total"].append(
                (4902 if name == "atomic" else a + b * bool(h), median(r[1] for r in series[k]))
            )
        entry = dict(family=name)
        for label, values in obs.items():
            entry[label + "N"] = len(values)
            entry[label] = float(
                sum(abs(x * den / 5000 - y) for x, y in values) * 100 / sum(y for x, y in values)
            )
        answers.append(entry)
    return answers


@cache
def diagnostic():
    atomic = []
    for f in FLOWS:
        a = derive(("total4902", f, "equal", "F"))
        b = derive(("4902", f, "equal", "F"))

        def paths(v):
            return [x["winner"]["ids"] for x in v[2]["events"] if x["event"] == "select"]

        # Equivalent atomic rule charges full D on every V, even terminal roots.
        old = sum(4902 + x["winner"]["V"] for x in a[2]["events"] if x["event"] == "select")
        atomic.append(
            [f, old == a[0]["ticks"], paths(a) == paths(b), old, a[0]["ticks"], b[0]["ticks"]]
        )
    return dict(negative=choose(), atomic=atomic, errors=errors(), isolation=fit_evidence(0)[1])


def contents(folder=TIMING.parents[1] / "E016/tables"):
    def read(pairs):
        return unique(pairs)

    return {
        **{k: rows(folder / (k + ".gz")) for k in ("scan", "pairs")},
        **{
            k: json.loads((folder / (k + ".json")).read_bytes(), object_pairs_hook=read)
            for k in ("fit", "diagnostic")
        },
    }


@cache
def expected_pairs():
    stats = {}
    for g in ("4902", "4000", "3000", "2000", "shape", *map(str, BLOCKS)):
        for f, term, r in product(
            HOLD if g in map(str, BLOCKS) else FLOWS, ("equal", "tiered"), "ALFU"
        ):
            stats[f"{g}-{f}-{term}-{r}"] = derive((g, f, term, r))[0]
    return pairs(stats)


def validate(data, stats=None):
    same(data["fit"], {str(b): fit_evidence(b)[0] for b in (0, *BLOCKS)}, "training prices")
    same(data["diagnostic"], diagnostic(), "diagnostic")
    same(data["pairs"], expected_pairs() if stats is None else pairs(stats), "paired deltas")
    same(data["scan"], scan(), "price sweep")
    totals = [derive(("4902", f, "equal", "A"))[0]["ticks"] for f in FLOWS]
    cross = []
    for fs in [FLOWS, HOLD]:
        indices = [FLOWS.index(f) for f in fs]
        cross.append(
            next((x[0] for x in data["scan"] if sum(x[1 + i] - totals[i] for i in indices) >= 0), None)
        )
    return cross


def audit_tables(folder, stats):
    return validate(contents(folder), stats)
