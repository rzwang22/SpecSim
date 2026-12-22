"""Cross-check flat exports against independently verified per-event projections."""

from itertools import product
from .reference import A, S, N, OLD, NEW, rows, name, unique, same, check
from .checks import stable, stats, verdict, combine, sample, diff


SCHEMA = {
    "deployment": "series tau candidates target block picked predicted_ties optimal uniform avg_u rel_u local avg_l rel_l space avg_s rel_s total avg_t rel_t transfer_IT",
    "totals": "series tau block arm drain ttft response equal tiered mean_drain mean_ttft mean_response equal_rate tiered_rate ttft_p95 response_p95",
    "streams": "series tau flow delta_P delta_1 delta_2 delta_3 direction strict_reversals best_P best_1 best_2 best_3 winner",
    "people": "series tau block pair flow tick ttft response equal tiered first_path equal_harmed equal_rescued tier_harmed tier_rescued ttft_slower response_slower",
}


def check_tables(out, points):
    def view(k, n):
        raw = (out / (k + ".tsv")).read_text().splitlines()
        names = SCHEMA[k].split()
        check(raw and raw[0].split("\t") == names, ("header", k))
        check(all(r.count("\t") == len(names) - 1 for r in raw[1:]), ("width", k))
        return unique((tuple(x[:n]), x[n:]) for x in (r.split("\t") for r in raw[1:]))

    streams, people, totals, deploy = [
        view(*q) for q in [("streams", 3), ("people", 5), ("totals", 4), ("deployment", 5)]
    ]

    def verify(table, key, wanted):
        same(table.pop(tuple(map(str, key)), None), list(map(str, wanted)), key)

    for suite, fl, bids, grid in [
        ("AS", S, OLD, points),
        ("CS", S, NEW, (0, 750, 1700)),
        ("CN", N, NEW, (0, 750, 1700)),
    ]:
        p = out / suite[0]
        cases = dict(rows(p / "cases.gz"))
        jobs = dict(rows(p / "jobs.gz"))
        arms = A[1:] if suite == "AS" else A
        for t in grid:

            def value(f, a, b):
                return cases[name(f, a, b, t)]

            for f in (*fl, "all"):
                seq = []
                ties = []
                for b in bids:
                    times = {
                        a: sum(value(i, a, b)["ticks"] for i in fl if i == f or f == "all")
                        for a in arms
                    }
                    seq.append(times["IT"] - times["L"])
                    ties.append("+".join(a for a in arms if times[a] == min(times.values())))
                verify(
                    streams,
                    [suite, t, f],
                    [
                        *seq,
                        stable(seq[1:]),
                        sum(d * seq[0] < 0 for d in seq[1:]),
                        *ties,
                        ties[1] if len(set(ties[1:])) == 1 else "variable",
                    ],
                )
            for b in bids:
                for a in arms:
                    z = combine([sample(value(f, a, b)) for f in fl])
                    verify(totals, [suite, t, b, a], [*z["sums"], *z["means"], *z["p95"]])
                for n, j in product(range(2, len(arms) + 1), range(3)):

                    def scores(h):
                        return {i: {a: stats(value(i, a, h))[j] for a in A[-n:]} for i in fl}

                    u = verdict(scores(0), scores(b), dict.fromkeys(fl, 1))
                    verify(
                        deploy,
                        [suite, t, n, ("drain", "ttft", "response")[j], b],
                        [
                            u["choice"],
                            "+".join(u["ties"]),
                            "+".join(u["optimal"]),
                            *u["uniform"],
                            *u["individual"],
                            *u["space"],
                            *u["total"],
                            u["R"]["IT"] - min(u["R"].values()),
                        ],
                    )
                for f, x, y in product(fl, arms, arms):
                    if (x, y) not in (("IT", "L"), ("A", "L"), ("A", "IT")):
                        continue
                    z = diff(value(f, x, b), value(f, y, b), jobs, name(f, x, b, t), name(f, y, b, t))
                    codes = [
                        ",".join(i for i, r in sorted(z["people"].items()) if r[j] * sign > 0) or "-"
                        for j, sign in ((4, -1), (4, 1), (5, -1), (5, 1), (2, 1), (3, 1))
                    ]
                    verify(
                        people, [suite, t, b, x + "-" + y, f], [*z["delta"], z["first"] or "-", *codes]
                    )
    check(not (streams or people or totals or deploy), "extra export")
