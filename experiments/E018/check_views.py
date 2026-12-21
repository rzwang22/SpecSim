"""Read every rendered number from verified primitive rows in a separate interpreter."""

from fractions import Fraction
from statistics import median, mean
from itertools import product
from .audit import (
    rows,
    unique,
    vector,
    case,
    name,
    FLOWS,
    GROUPS,
    BLOCKS,
    ANCHORS,
    SWITCH,
    same,
    diff,
    effects,
)
from .ledger import table, people, direction


def verify_views(folder, data):
    cases = unique(rows(folder / "cases.gz"))

    def add(rows, *v):
        rows.append(" ".join(map(str, v)))

    def pair(f, d, t, a="orig", j=0, m="P"):
        return [cases[name(case(f, r, d, t=t, a=a, j=j, m=m))] for r in ("IT", "L")]

    def totals(group, *args):
        return list(map(sum, zip(*(diff(*[vector(x) for x in pair(f, *args)]) for f in group))))

    b = []
    for d, t in [(q, 0) for q in ANCHORS] + [(1994, t) for t in SWITCH]:
        add(b, "anchor", d, t, *totals(FLOWS, d, t))
    for f in FLOWS:
        add(b, "omit", f, *totals([i for i in FLOWS if i != f], 1994, 0))
    for r in ("A", "L", "I", "T", "IT"):
        add(b, "control", r, *map(sum, zip(*(vector(cases[name(case(f, r))]) for f in FLOWS))))
    box = unique(
        (tuple(i), (links, meas, changes)) for i, links, meas, changes in rows(folder / "boxes.gz")
    )
    body = {}
    for (f, r, q, e), (links, z, changes) in box.items():
        x = [cases[k] for k in links]
        add(b, "box", f, r, q, e, [u["ticks"] for u in x], z, changes)
        for i in x[0]["people"]:
            vals = []
            for u in x:
                p = u["people"][i]
                vals.append(
                    [p[k] for k in ("wait", "service", "ttft", "response")]
                    + [int(not any(v["late"])) for v in (p, p["tiered"])]
                )
            body[f, r, q, e, i] = effects(vals)
        if r == "IT":
            body[f, "IT-L", q, e, "sum"] = [diff(m, n) for m, n in zip(z, box[f, "L", q, e][1])]
    same(
        sorted(rows(folder / "effects.gz")),
        sorted([*k, v] for k, v in body.items()),
        "personal effects",
    )
    add(
        b,
        "sensitivity columns: arrival rotation d tau first-flow delta[D,F,R,equal,tiered] wins/ties/losses concentration worst-TTFT worst-response",
    )
    for a, j in [("spread", 0), ("gap", 0), ("orig", 1), ("orig", 2), ("orig", 3)]:
        for d, t in product((1469, 1994), (0, 500)):
            for group in GROUPS if j else [FLOWS]:
                y = [pair(f, d, t, a, j) for f in group]
                z = [u["ticks"] - v["ticks"] for u, v in y]
                losses = [
                    max(
                        (p[k] - v["people"][i][k], u["sources"][i])
                        for u, v in y
                        for i, p in u["people"].items()
                    )
                    for k in ("ttft", "response")
                ]
                den = sum(map(abs, z))
                add(
                    b,
                    "sensitivity",
                    a,
                    j,
                    d,
                    t,
                    group[0],
                    totals(group, d, t, a, j),
                    [sum(i < 0 for i in z), z.count(0), sum(i > 0 for i in z)],
                    round(max(map(abs, z)) / den, 4) if den else None,
                    *losses,
                )
            if t and not j:
                for ix, r in enumerate(("IT", "L")):
                    busy = idle = 0
                    first = []
                    for f in FLOWS:
                        u, v = [pair(f, d, t0, a)[ix] for t0 in (0, t)]
                        busy += v["busy"]["W"]
                        idle += v["idle"] - u["idle"]
                        if u["path"] != v["path"]:
                            first.append(
                                (
                                    f,
                                    next(
                                        (
                                            n
                                            for n, (x, y) in enumerate(zip(u["path"], v["path"]), 1)
                                            if x != y
                                        ),
                                        min(u["rounds"], v["rounds"]) + 1,
                                    ),
                                )
                            )
                    add(b, "change", a, d, r, "W", busy, "idle", idle, "first", first)
    same((folder / "b.txt").read_text().splitlines(), b, "B table")
    c = [str(data["env"])]
    for field in ("forward", "read", "total", "build", "select"):
        vals = [x["ns"][field] for x in data["records"] if field in x["ns"]]
        add(c, field, len(vals), median(vals), max(vals))
    profiles = unique((b, (w, z)) for b, w, z in rows(folder / "analysis.gz"))
    prices = unique(rows(folder / "prices.gz"))
    for seed in BLOCKS:
        w, z = profiles[seed]
        p = prices[seed]
        add(
            c,
            "block",
            seed,
            "den",
            p["den"],
            "noise",
            p["abs_median"],
            p["peak"],
            "WAPE work,key",
            [[k, *[round(float(Fraction(v)), 6) for v in w[k]]] for k in ("D1", "V")],
        )
        add(
            c,
            "loss",
            max((x["regret"], k) for k, x in z.items()),
            mean(x["regret"] for x in z.values()),
            "pair MAE",
            mean(x["absolute"] for x in z.values()),
        )
        for group in [*GROUPS, FLOWS]:
            for m in "PDVR":
                add(
                    c,
                    "group",
                    group[0],
                    len(group),
                    m,
                    *totals(group, 1994, 0, "orig", 0, "P" if m == "P" else str(seed) + "_" + m),
                )
        for f in FLOWS:
            x = z[f]
            add(
                c,
                "pair",
                f,
                [v[0] for v in x["values"]],
                "error",
                x["error"],
                "loss",
                x["regret"],
                "shared",
                x["shared"],
                "only",
                [sum(abs(r[1]) for r in x["residual"] if r[2] == s) for s in ("D1", "V")],
                "D,V,I",
                [a[0] for a in x["effects"]["pair"]],
            )
    for f in [*FLOWS, "all"]:
        ds = [
            totals(FLOWS if f == "all" else [f], 1994, 0, "orig", 0, str(b) + "_R")[0] for b in BLOCKS
        ]
        z = direction(ds)
        add(c, "rank", f, ds, {"不确定": "uncertain", "平": "tie", "未覆盖": "uncovered"}.get(z, z))
    same((folder / "cost.txt").read_text().splitlines(), c, "C table")
    same((folder / "paired.md").read_text(), table(folder), "paired")
    same((folder / "people.txt").read_text().splitlines(), list(people(folder)), "IDs")
