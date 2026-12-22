"""Independent post-measurement diagnostics. Only align prices on closed paths."""

from collections import defaultdict, Counter
from fractions import Fraction as Q
from itertools import zip_longest
from pathlib import Path
import sys
from experiments.E013.work import save
from . import oracle, rates, infer
from .actual import FLOW, rows, check, same


def align(src, raw, stats):
    baseline = dict(rows(src / "jobs.gz"))
    predictions = ["P-0", *[tag + "-" + str(b) for tag in ("R0", "R+") for b in range(19001, 19004)]]
    for (z, actual), result in zip(raw, stats, strict=True):
        b = z["seed"]
        paired = {}
        first = {}
        mismatches = []
        counts = Counter()
        for x, r in zip(z["runs"], actual, strict=True):
            f, a, rep = x["flow"], x["arm"], x["rep"]
            name = f + "-" + a
            key = name + "-" + str(rep)
            counts.update(r["counts"])
            counts.update(["calls"] * len(r["jobs"]))
            mismatches.extend([[key, *v] for v in r["bad"]])
            path = [[j, s, h] for j, s, h, ns, build, select in r["jobs"]]
            expected = [u[:3] for u in baseline[name + "-P-0-0"]]
            first[key] = next(
                ([i, u, v] for i, (u, v) in enumerate(zip_longest(path, expected), 1) if u != v), None
            )
            paired[key] = r["jobs"]
        result_rows = {}
        if not any(first.values()):
            for rate in predictions:
                shared = unique = 0
                group = Counter()
                for f in oracle.N:
                    for rep in range(2):
                        work = []
                        for a in ("IT", "L"):
                            seq = paired[f + "-" + a + "-" + str(rep)]
                            forecast = baseline[f + "-" + a + "-" + rate + "-0"]
                            items = defaultdict(list)
                            for (i, s, h, ns, build, select), (j, k, u, at, charge) in zip(
                                seq, forecast, strict=True
                            ):
                                same([i, s, h], [j, k, u], "closed action")
                                # R+ embeds control. P and R0 forecast only the device component.
                                cost = ns + (build + select if rate.startswith("R+") else 0)
                                items[h].append((s, 5000 * cost - charge * z["den"]))
                            work.append(items)
                        for h in sorted(work[0].keys() | work[1].keys()):
                            for l, r in zip_longest(work[0][h], work[1][h]):
                                group[("shared_" if l and r else "unique_") + (l or r)[0]] += (
                                    l[1] if l else 0
                                ) - (r[1] if r else 0)
                for field in ("shared_D1", "shared_V", "unique_D1", "unique_V"):
                    group[field] += 0
                drift = {k: Q(n, 10000) for k, n in group.items()}
                diff = {
                    k: result["totals"]["IT"][k] - result["totals"]["L"][k]
                    for k in result["totals"]["L"]
                }
                drift["omitted"] = Q(0) if rate.startswith("R+") else diff["build"] + diff["select"]
                drift["residual"] = diff["residual"]
                check(
                    sum(drift.values()) == -result["deploy"][rate.replace("-", "") + "/2/all"]["error"],
                    "signed error",
                )
                result_rows[rate] = drift
        yield dict(
            block=b,
            jobs=paired,
            counts=dict(counts),
            changes=mismatches,
            first=first,
            drift=infer.wire(result_rows),
        )


def audit(src, cpu, formal=True):
    (bounds,) = rows(src / "bounds.gz")
    prices = rates.audit(bounds)
    info = oracle.validate(src, prices)
    check((src / "engine.txt").read_text() == " ".join(map(str, info)) + "\n", "engine counts")
    print("input reference", *info, flush=True)
    raw, summary = infer.audit(src, cpu, formal)
    alignment = list(align(src, raw, summary))
    save(src / "alignment.gz", alignment)
    for x, v in zip(alignment, summary, strict=True):
        print(
            "continuous",
            x["block"],
            x["counts"]["calls"],
            len(x["changes"]),
            sum(bool(t) for t in x["first"].values()),
            v["deploy"]["P0/2/all"]["uniform"],
            flush=True,
        )
    from .numbers import render

    (src / "verified.md").write_text(render(summary, alignment))


if __name__ == "__main__":
    audit(Path(sys.argv[1]), FLOW / "cpu")
