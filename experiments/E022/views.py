"""Exact display tables. No fitted quantities. Input is checked by audit before export."""

from collections import Counter
from fractions import Fraction as F
from .format import read, decode, require


def tables(out):
    folder = out / "post"
    data = decode((folder / "cost.json").read_bytes())["groups"]
    jobs = Counter()
    for b, f, k, a, n, j, t, key, size, total in read(folder / "work.gz"):
        for group in (f, "k" + str(k)):
            jobs[group, t, size, key, a] += 1
    with (out / "physical.tsv").open("x") as fp:
        print("group", "stage", "padded_rows", "key", "I", "L", "H", "Q", sep="\t", file=fp)
        for item in sorted({t[:4] for t in jobs}):
            print(*item, *[jobs[(*item, a)] for a in "ILHQ"], sep="\t", file=fp)
    with (out / "cost.tsv").open("x") as fp:
        keys = "calls_D1 calls_V heads_D1 heads_V T D1 build select V entry residual".split()
        print("group", "arm", "runs", "factor", *keys, sep="\t", file=fp)
        for group in sorted({k.split("/")[0] for k in data}):
            scale = 8 if group.startswith("k") or group == "global" else 1
            for a in "ILHQ":
                row = data[group + "/" + a]
                vals = [F(row[m]) * scale for m in keys]
                require(sum(vals[5:]) == vals[4], "components")
                print(group, a, row["n"], scale, *vals, sep="\t", file=fp)
    with (out / "people.tsv").open("x") as fp:
        head = "comparison group n wait ttft response equal_rescued equal_new equal_late_H equal_late_alt tiered_rescued tiered_new tiered_late_H tiered_late_alt"
        print(head.replace(" ", "\t"), file=fp)
        for label, d in decode((folder / "harm.json").read_bytes())["occurrences"].items():
            line = [*label.split("/"), d["n"]]
            for name in ("wait", "ttft", "response"):
                line.append("/".join(map(str, d[name]["counts"])))
            for name in ("equal", "tiered"):
                v = d[name]
                line.extend([v["rescue"], v["new"], *v["late"]])
            print(*line, sep="\t", file=fp)
