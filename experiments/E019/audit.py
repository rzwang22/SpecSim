"""Full input-derived and derived-table checks. Execute under python -S."""

from fractions import Fraction
from itertools import product, combinations
from pathlib import Path
from hashlib import sha256
from collections import defaultdict
import sys
from experiments.E018.audit import clock as historic_clock, rebuild
from experiments.E018.snapshot import expand as historic
from .snapshot import expand
from .cpu import validate
from .reference import (
    S,
    N,
    A,
    OLD,
    NEW,
    DATA,
    verify,
    rows,
    same,
    unique,
    check,
    name,
    digest,
)
from .checks import combinations_check, check_panel, diff

GRID = (0, 627, 628, 642, 643, 708, 709, 750, 962, 963, 1481, 1654, 1700, 1774, 1872, 1933, 1994, 1995)
TAU = (0, 750, 1700)


def read_cases(p, rates):
    cases = unique(rows(p / "cases.gz"))
    jobs = unique(rows(p / "jobs.gz"), cases)
    sw = unique(rows(p / "switch.gz"), cases)
    index = unique(((x[0], x[1:]) for x in rows(p / "index.gz")), cases)
    check({v.name for v in (p / "raw").iterdir()} == {k + ".gz" for k in cases}, p)
    count = 0
    for k, x in cases.items():
        h = p / "raw" / (k + ".gz")
        (raw,) = rows(h)
        f, a, b, t, part, tag = k.split("-")
        same(verify(k, raw, rates.get(int(b))), x, k)
        ev = raw["events"]
        reg = raw["registrations"]
        same(
            index[k], [len(ev), len(reg), sha256(h.read_bytes()).hexdigest(), digest(reg), digest(x)], k
        )
        work = [
            [e["step"], e["stage"], e.get("physical_key"), e["t_us"], e["duration_us"]]
            for e in ev
            if e["event"] == "start"
        ]
        same(jobs[k], work, k)
        count += len(work)
        people = x["people"]
        check(not x["idle"] and min(q["stop"] for q in people.values()) > 11000, k)
        w = []
        for e in ev:
            if e["event"] != "begin" or not e["changed"]:
                continue
            at = e["t_us"]
            w.append(
                [
                    e["step"],
                    at,
                    sorted(i for i, u in people.items() if u["first"] <= at),
                    sorted(i for i, u in people.items() if u["stop"] <= at),
                    sorted(i for i, u in people.items() if at < u["arrival"] <= at + int(t)),
                ]
            )
        same(sw[k], w, "switch")
        base = cases.get(name(f, a, int(b), 0, part, tag))
        if base:
            for i, u in people.items():
                for field, seen in (("ttft", 2), ("response", 3)):
                    same(
                        u[field] - base["people"][i][field],
                        sum(i not in z[seen] for z in w) * int(t),
                        (k, i, field),
                    )
    print("input", p.name, len(cases), count, flush=True)
    return cases, jobs


def audit_a(p, cases, jobs):
    (d,) = rows(p / "domain.gz")
    main = list(product(S, A[1:], OLD, GRID))
    lines = []
    extra = set()
    coef = {}
    for b in OLD:
        for f in (*S, "all"):
            group = S if f == "all" else (f,)

            def delta(key):
                return sum(
                    cases[name(i, "IT", b, 0)][key] - cases[name(i, "L", b, 0)][key] for i in group
                )

            z, n = coef[b, f] = (delta("ticks"), delta("switches"))
            k = Fraction(-z, n)
            neigh = []
            for t in (int(k) - 1, int(k), int(k) + 1):
                if k >= 0 and t >= 0 and abs(t - k) <= 1:
                    neigh.append([t, z + t * n, "L" if z + t * n >= 0 else "IT"])
                    extra.update(product(group, A[1:], [b], [t]))
            lines.append([b, f, z, n, str(k), neigh])
    same(rows(p / "lines.gz"), lines, "intersection")
    extra = sorted(extra - set(main))
    prior = dict(rows(DATA.parent / "E018/cases.gz"))
    overlap = []
    for f, a, b, t in main + extra:
        tag = "P" if not b else f"{b}_R"
        key = f"orig-0-{f}-{a}-1994-1994-{t}-{tag}"
        if key in prior:
            k = name(f, a, b, t)
            overlap.append(k)
            same(cases[k], prior[key], "historical")
    same(d, [main, extra, overlap], "A labels")
    check(
        cases.keys()
        == {name(*v) for v in main + extra} | {name("S01", "IT", 0, t, tag="tiered") for t in (0, 750)},
        "A domain",
    )
    for t in (0, 750):
        l = []
        for tag in ("tiered", "base"):
            ev = rows(p / "raw" / (name("S01", "IT", 0, t, tag=tag) + ".gz"))[0]["events"]
            l.append(
                [
                    {k: v for k, v in e.items() if k not in ("first_budget_us", "period_us", "case_id")}
                    for e in ev
                ]
            )
        same(*l, "passive")
    for t, tab in zip(GRID, rows(p / "panel.gz"), strict=True):
        check_panel(tab, cases, jobs, S, OLD, t)
    for t, z in enumerate_range(rows(p / "scan.gz"), 2601):

        def eval_line(b, f):
            d, n = coef[b, f]
            return d + n * t

        q = [[eval_line(b, f) for f in (*S, "all")] for b in OLD]
        ok = all(x * y > 0 for alt in q[1:] for x, y in zip(alt[:-1], q[0][:-1])) and all(
            alt[-1] * q[0][-1] < 0 for alt in q[1:]
        )
        same(z, [t, q, ok], t)


def enumerate_range(seq, n):
    check(len(seq) == n, n)
    return enumerate(seq)


def noise(folder, cases, jobs, w, cpu):
    bank = defaultdict(dict)
    for x in cpu["records"]:
        bank[x["block"], x["name"]][x["rep"]] = x["ns"]["total"]
    table = unique(((r["block"], tuple(r["reps"]), r["recal"]), r) for r in rows(folder / "noise.gz"))
    for b in OLD[1:]:

        def med(k, sub):
            return sorted(bank[b, k][j] for j in sub)[len(sub) // 2]

        def deno(sub):
            return sorted(med(k, sub) for k in w["cal"])[42]

        for n in [1, 3, 5]:
            for group, flag in product(combinations(range(5), n), [True, False]):
                d = deno(group if flag else range(5))
                price = {
                    k: max(1, int(Fraction(med(k, group) * 5000, d) + Fraction(1, 2)))
                    for k in w["keys"]
                }
                path = []
                stops = []
                grid = [0] * 3
                for f, a in product(S, ("IT", "L")):
                    k = name(f, a, 0, 0)
                    elapsed = 0
                    first = min(y["stop"] for y in cases[k]["people"].values())
                    for _, _, h, t, u in jobs[k]:
                        elapsed += price[h]
                        if first == t + u:
                            stops.append(elapsed)
                    path.append(elapsed)
                    for j, t in enumerate(TAU):
                        grid[j] += (elapsed + cases[k]["switches"] * t) * (1 if a == "IT" else -1)
                check(len(stops) == 16 and min(stops) > 11000, "path")
                same(
                    table.pop((b, group, flag), None),
                    dict(
                        block=b,
                        reps=group,
                        recal=flag,
                        den=d,
                        delta=grid[0],
                        grid=grid,
                        times=path,
                        first=min(stops),
                    ),
                    "noise",
                )
    check(not table, "noise domain")


def audit_c(p, cases, jobs, pred):
    main = {name(*k) for k in product(S + N, A, NEW, TAU)}
    for _, _, data, _ in pred:
        for k, h, z in data:
            same(digest(rows(p / "raw" / (k + ".gz"))[0]), h, k)
            same(cases[k], z, "frozen P")
    table = unique(((g, t), r) for g, t, *r in rows(p / "panel.gz"))
    for group, t in product((S, N), TAU):
        check_panel(table.pop((group[0][0], t)), cases, jobs, group, NEW, t)
    check(not table, "C domains")
    attrs = []
    for t, n in product(TAU, (2, 3)):
        arms = A[-n:]

        def total(a, b):
            return sum(cases[name(f, a, b, t)]["ticks"] for f in N)

        x = min(arms, key=lambda a: total(a, 0))
        order = [(total(x, b) - total(y, b), b, y) for b in NEW[1:] for y in arms if y != x]
        gap, b, y = max((q for q in order if q[0]), key=lambda q: q[0], default=order[0])
        f = max(N, key=lambda i: cases[name(i, x, b, t)]["ticks"] - cases[name(i, y, b, t)]["ticks"])
        detail = []
        for h in "PDVR":
            l, r = [name(f, a, 0 if h == "P" else b, t, h if h in "DV" else "R") for a in (x, y)]
            main.update((l, r))
            detail.append([h, [l, r], diff(cases[l], cases[r], jobs, l, r)])
        attrs.append([t, n, gap, b, x, y, f, detail])
    same(rows(p / "focus.gz"), attrs, "attribution")
    check(main == cases.keys(), "missing arms")


def run(out):
    old = DATA.parent / "E018"
    prior = unique(rows(old / "prices.gz"), OLD[1:])
    historical = historic(old / "cpu.gz")
    w = rebuild()
    historic_clock(w, historical, prior)
    pred = rows(DATA / "prediction.gz")
    rates, diag, widths = validate(rows(DATA / "work.gz")[0], pred, expand(DATA / "cpu.gz"))
    for h, d in [("numeric", [diag]), ("prices", sorted(rates.items())), ("widths", widths)]:
        same(rows(out / "C" / (h + ".gz")), d, h)
    book = {k: v["ticks"] for k, v in {**prior, **rates}.items()}
    cases, jobs = read_cases(out / "A", book)
    audit_a(out / "A", cases, jobs)
    resets, _ = read_cases(out / "B", book)
    tags = {
        name(S[int(x) - 1], a, b, 0, tag=f"reset{i}{j}")
        for i, z in enumerate(["12345678", "12345674", "1345"])
        for j, x in enumerate(z)
        for a, b in product(A[1:], OLD)
    }
    check(resets.keys() == tags, "cold resets")
    for k, v in resets.items():
        same(v, cases[k.rsplit("-", 1)[0] + "-base"], "cold")
    noise(out / "B", cases, jobs, w, historical)
    combinations_check(out / "B", cases)
    data, jobs = read_cases(out / "C", book)
    audit_c(out / "C", data, jobs, pred)
    from .tsv import check_tables

    check_tables(out, GRID)
    print("input, CPU, panels and expanded combinations verified", flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
