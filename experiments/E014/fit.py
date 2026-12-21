"""Training-only tariff fitting. Never feed a measurement identifier to a policy."""

from collections import defaultdict
from fractions import Fraction
from statistics import median
from functools import cache
from experiments.E013.work import DATA, read
from specsim.context import Curve

BLOCKS = (13013, 23013, 33013)
TRAIN = ("S01", "S04", "S05", "S06")
HOLD = ("S02", "S03", "S07", "S08")


def build(samples, denominator):
    def positive(n):
        return type(n) in (int, Fraction) and n > 0

    if not samples or not positive(denominator):
        raise ValueError("positive data required")
    buckets = defaultdict(list)
    for m, s, ns in samples:
        if type(m) is not int or m not in (1, 2) or type(s) is not int or s < 1 or not positive(ns):
            raise ValueError("invalid measured shape")
        for index in [(), (m,), (m, sum(s > v for v in (8, 16, 24)))]:
            buckets[index].append(Fraction(ns))
    cells = []
    proof = []
    for m in (1, 2):
        for b in range(4):
            attempts = []
            for key, source in (((m, b), "bin"), ((m,), "member"), ((), "global")):
                if key in buckets:
                    break
                attempts.append(source)
            x = median(buckets[key])
            value = x * 5000 / denominator
            tick = max(1, int(value + Fraction(1, 2)))
            cells.append((tick, source))
            proof.append(
                dict(
                    m=m,
                    band=b,
                    keys=len(buckets[key]),
                    ns=str(x),
                    raw=str(value),
                    ticks=tick,
                    source=source,
                    empty=attempts,
                    rounding_ticks=str(tick - value),
                )
            )
    return Curve(tuple(cells)), proof


def train(block=None, folder=DATA / "timing"):
    if block is not None and block not in BLOCKS:
        raise ValueError("block")
    samples = defaultdict(list)
    keys = {}
    for key, item in read(folder / "keys.gz"):
        if not key.startswith("train/V/"):
            continue
        if item["case"][:3] not in TRAIN or key in keys:
            raise ValueError("training partition")
        keys[key] = item["shape"]
    ar = set()
    for cid, j, stage, k in read(folder / "links.gz"):
        if stage == "V" and (cid[:3] in TRAIN) != (k in keys):
            raise ValueError("training link")
        if k in keys and "-ar_single#" in cid and keys[k]["m"] == 2:
            ar.add(k)
    for seed in [block] if block else BLOCKS:
        counts = defaultdict(int)
        for k, t, *_ in read(folder / f"{seed}.gz"):
            if k in keys:
                if type(t) is not int or t <= 0:
                    raise ValueError("timing")
                samples[k].append(t)
                counts[k] += 1
        if counts != {key: 5 for key in keys}:
            raise ValueError("samples")
    if not ar:
        raise ValueError("missing normalization")
    den = median([Fraction(median(samples[k])) for k in ar])
    curve, proof = build(
        [(shape["m"], shape["S"], median(samples[key])) for key, shape in keys.items()], den
    )
    return curve, dict(ar_keys=len(ar), denominator=str(den), training=len(keys), cells=proof)


if __name__ == "__main__":
    import json

    print(
        json.dumps({str(k or "pooled"): train(k)[1] for k in (None, *BLOCKS)}, sort_keys=True, indent=2)
    )
