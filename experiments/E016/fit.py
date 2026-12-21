"""Training-only D prices. Diagnostics consume separate holdout summaries."""

from fractions import Fraction
from statistics import median
from collections import defaultdict
from functools import cache
from experiments.E014.fit import train, TRAIN, HOLD, BLOCKS
from experiments.E013.work import DATA, read

TIMING = DATA / "timing"


def keys(block=None, folder=TIMING, part="train"):
    shapes = {}
    for k, r in read(folder / "keys.gz"):
        if k.startswith(part + "/D/"):
            if k in shapes or r["case"][:3] not in (TRAIN if part == "train" else HOLD):
                raise ValueError("split")
            shapes[k] = r["shape"]
    buckets = defaultdict(list)
    for b in [block] if block else BLOCKS:
        counts = dict.fromkeys(shapes, 0)
        for k, t, _, x, *tail in read(folder / f"{b}.gz"):
            if k in shapes:
                y = tail[4]
                if any(type(v) is not int or v < 0 for v in (t, x, y)) or not x or t < x:
                    raise ValueError("invalid timing")
                buckets[k].append([t, x, y, t - x - y, t - x])
                counts[k] += 1
        if set(counts.values()) != {5}:
            raise ValueError("block coverage")
    return [(k, s, [median(col) for col in zip(*buckets[k])]) for k, s in shapes.items()]


def dimensions(s):
    yield "D1", s["H"], 1
    if s["branch_lengths"]:
        yield "D2", s["branch_lengths"], 4


def build(rows, v):
    base = []
    cells = defaultdict(list)
    for k, s, values in rows:
        if s["m"] == 2 and len(s["branch_lengths"]) == 4:
            base.append(values[:4])
        for stage, h, j in dimensions(s):
            band = sum(max(h) > x for x in (8, 16, 24))
            for suffix in ((), (len(h),), (len(h), band)):
                cells[(stage,) + suffix].append(Fraction(values[j]))
    if (len(rows), len(base), len(cells["D2",]), v["ar_keys"]) != (140, 115, 131, 85):
        raise ValueError("key coverage")
    fees = {}
    evidence = {}
    for stage, n in (("D1", 2), ("D2", 4)):
        for m in range(1, n + 1):
            for b in range(4):
                for suffix, origin in [((m, b), "bin"), ((m,), "count"), ((), "global")]:
                    if group := cells.get((stage,) + suffix):
                        break
                ns = median(group)
                ticks = int(ns * 5000 / Fraction(v["denominator"]) + Fraction(1, 2))
                key = f"{stage}/{m}/{b}"
                fees[key] = [ticks, origin]
                evidence[key] = [len(group), str(ns), ticks, origin]
    return fees, dict(
        base=[median(col) for col in zip(*base)], keys=[140, 115, 131], cells=evidence, V=v
    )


@cache
def fit(block=None, folder=TIMING):
    v, source = train(block, folder)
    d, proof = build(keys(block, folder), source)
    return v, d, proof


def scalar(p):
    t, x, *_ = fit()[2]["base"]
    a = int(Fraction(p * x, t) + Fraction(1, 2))
    return dict(a=a, b=p - a)
