"""Human-readable views of the retained and independently checked projections."""

from experiments.E013.work import read
from .engine import OLD, NEW, FLOWS, N, label
from .old import POINTS
from .loss import ORDER


def direction(v):
    if all(z > 0 for z in v):
        return "L"
    if all(z < 0 for z in v):
        return "IT"
    if not any(v):
        return "tie"
    return "uncertain"


def winners(seq):
    if all(x == seq[0] for x in seq):
        return "+".join(seq[0])
    return "variable"


def export(folder):
    stream = [
        "series tau flow delta_P delta_1 delta_2 delta_3 direction strict_reversals best_P best_1 best_2 best_3 winner".split()
    ]
    people = [
        "series tau block pair flow tick ttft response equal tiered first_path equal_harmed equal_rescued tier_harmed tier_rescued ttft_slower response_slower".split()
    ]
    totals = [
        "series tau block arm drain ttft response equal tiered mean_drain mean_ttft mean_response equal_rate tiered_rate ttft_p95 response_p95".split()
    ]
    deploy = [
        "series tau candidates target block picked predicted_ties optimal uniform avg_u rel_u local avg_l rel_l space avg_s rel_s total avg_t rel_t transfer_IT".split()
    ]
    for suite in ("A", "C"):
        cases = dict(read(folder / suite / "cases.gz"))
        tab = read(folder / suite / "panel.gz")
        if suite == "A":
            tab = [["S", t, *v] for t, v in zip(POINTS, tab, strict=True)]
        for g, t, views, pairs, loss in tab:
            group = FLOWS if g == "S" else N
            source = suite + g
            blocks = OLD if suite == "A" else NEW
            arms = ORDER[1:] if suite == "A" else ORDER
            for f in group + ["all"]:
                rows = []
                best = []
                for b in blocks:
                    if f == "all":
                        cost = {a: q["sums"][0] for h, _, a, q in views if b == h}
                    else:
                        cost = {a: cases[label(f, a, b, t)]["ticks"] for a in arms}
                    rows.append(cost["IT"] - cost["L"])
                    best.append([a for a in arms if cost[a] == min(cost.values())])
                stream.append(
                    [
                        source,
                        t,
                        f,
                        *rows,
                        direction(rows[1:]),
                        sum(x * rows[0] < 0 for x in rows[1:]),
                        *["+".join(x) for x in best],
                        winners(best[1:]),
                    ]
                )
            for b, _, a, v in views:
                totals.append([source, t, b, a, *v["sums"], *v["means"], *v["p95"]])
            for b, _, f, x, y, p in pairs:
                details = p["people"]
                lists = (
                    p["harm"][0]
                    + p["harm"][1]
                    + [sorted(i for i, v in details.items() if v[h] > 0) for h in (2, 3)]
                )
                people.append(
                    [
                        source,
                        t,
                        b,
                        x + "-" + y,
                        f,
                        *p["delta"],
                        p["first"] or "-",
                        *[",".join(ls) or "-" for ls in lists],
                    ]
                )
            for b, _, n, j, q in loss:
                deploy.append(
                    [
                        source,
                        t,
                        n,
                        ("drain", "ttft", "response")[j],
                        b,
                        q["choice"],
                        "+".join(q["ties"]),
                        "+".join(q["optimal"]),
                        *q["uniform"],
                        *q["individual"],
                        *q["space"],
                        *q["total"],
                        q["R"]["IT"] - min(q["R"].values()),
                    ]
                )
    for k, seq in [("streams", stream), ("people", people), ("totals", totals), ("deployment", deploy)]:
        with (folder / (k + ".tsv")).open("x") as out:
            for row in seq:
                print(*row, sep="\t", file=out)
