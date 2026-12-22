"""Affine continuation is certified from busy P paths, then challenged at their boundaries."""

from fractions import Fraction
from itertools import product
from math import floor, ceil
from pathlib import Path
import sys
from experiments.E013.work import FLOWS, save
from .engine import OLD, Book, label, old_prices
from .loss import panel

POINTS = (
    0,
    627,
    628,
    642,
    643,
    708,
    709,
    750,
    962,
    963,
    1481,
    1654,
    1700,
    1774,
    1872,
    1933,
    1994,
    1995,
)
TWO = ("L", "IT")


def neighbors(v):
    if v < 0:
        return []
    return list(range(max(0, ceil(v) - 1), floor(v) + 2))


def run(out):
    book = Book(out, old_prices())
    main = list(product(FLOWS, TWO, OLD, POINTS))
    for k in main:
        book.add(*k)
    extra = set()
    lines = []
    for b in OLD:

        def diff(f):
            i, l = [book.cases[label(f, r, b, 0)] for r in ("IT", "L")]
            return [i[k] - l[k] for k in ("ticks", "switches")]

        v = {f: diff(f) for f in FLOWS}
        v["all"] = list(map(sum, zip(*v.values())))
        for f, (d, n) in v.items():
            cross = Fraction(-d, n)
            pts = neighbors(cross)
            lines.append(
                [b, f, d, n, str(cross), [[t, d + t * n, "IT" if d + t * n < 0 else "L"] for t in pts]]
            )
            extra.update(product(FLOWS if f == "all" else [f], TWO, [b], pts))
    extra = sorted(extra - set(main))
    for k in extra:
        book.add(*k)
    book.add("S01", "IT", 0, 0, tag="tiered", tier=True)
    book.add("S01", "IT", 0, 750, tag="tiered", tier=True)
    book.finish()
    scan = []
    for t in range(2601):
        group = [[d + t * n for b1, _, d, n, *_ in lines if b1 == b] for b in OLD]
        match = all(
            all(u * v > 0 for u, v in zip(group[0][:-1], g[:-1])) and group[0][-1] * g[-1] < 0
            for g in group[1:]
        )
        scan.append([t, group, match])
    hit = [x for x, _, yes in scan if yes]
    # E018 paid original R at zero and forecast at three common points.
    reuse = [label(*k) for k in main + extra if k[3] == 0 or (not k[2] and k[3] in (962, 963))]
    save(out / "domain.gz", [[main, extra, reuse]])
    save(out / "lines.gz", lines)
    save(out / "scan.gz", scan)
    save(out / "panel.gz", [panel(book, FLOWS, TWO, OLD, t) for t in POINTS])
    print("extras, overlap, scan", len(extra), len(reuse), len(hit), hit[:1], hit[-1:])
    print("first stop", min(p["stop"] for x in book.cases.values() for p in x["people"].values()))
    print("crossings", [l[:5] for l in lines if l[1] in ("S08", "all")])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
