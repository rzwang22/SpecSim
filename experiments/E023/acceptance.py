"""Pre-experiment anchors. Executed after, never imported by routing."""

import sys
from pathlib import Path
from .integrity import check, sha, exact, same


def population(out):
    vals = list(exact(out / "enumeration.gz", 4096, list))
    same(
        [sum(d[j] == "L" for f, i, l, d in vals) for j in (3, 4, 5)],
        [1143, 1185, 1185],
        "P and surrogates",
    )
    check(all(d[4] == d[5] for f, i, l, d in vals), "surrogate difference")
    reverse = {f: d[2] for f, i, l, d in vals if d[3] == "L" and d[4] == "IT"}
    same(reverse, dict(zip(["2868", "5668", "6268", "8446"], [-439, -60, -60, -286])), "reverse")
    same(sum(d[3] == "IT" and d[4] == "L" for f, i, l, d in vals), 46, "opposite")
    omega = [(f, d) for f, i, l, d in vals if d[:2] == [2, -1]]
    same([len(omega), sum(d[3] == "L" for f, d in omega)], [92, 46], "population")
    same(
        sha(out / "omega.txt"),
        "2e4c1f553c57d56ab059f715bbf3c5740336ea71a7ee38ba0e5dfb0ecf959a61",
        "identity",
    )
    print("population", len(vals), len(omega), reverse)


if __name__ == "__main__":
    population(Path(sys.argv[1]))
