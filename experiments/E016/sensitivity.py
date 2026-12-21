"""Out-of-sample diagnostics; no holdout observations passed to production fitting."""

from fractions import Fraction
from .fit import keys, fit, scalar, dimensions, BLOCKS, TIMING
from experiments.E013.work import read, save


def errors():
    data = keys(part="hold")
    _, grid, proof = fit()
    den = Fraction(proof["V"]["denominator"])
    fees = scalar(4902)
    result = []
    for family in ("atomic", "split", "shape"):
        parts = {}

        def add(key, pred, obs):
            parts.setdefault(key, []).append((abs(pred * den / 5000 - obs), obs))

        for _, s, ns in data:
            total = 0
            for stage, h, j in dimensions(s):
                if family == "atomic":
                    continue
                b = sum(max(h) > x for x in (8, 16, 24))
                p = (
                    grid[f"{stage}/{len(h)}/{b}"][0]
                    if family == "shape"
                    else fees["a" if j == 1 else "b"]
                )
                total += p
                add(stage, p, ns[j])
            add("total", 4902 if family == "atomic" else total, ns[0])
        row = dict(family=family)
        for k, seq in parts.items():
            a, z = map(sum, zip(*seq))
            row[k] = float(a * 100 / z)
            row[k + "N"] = len(seq)
        result.append(row)
    return result


def isolate(tmp):
    from .inputs import arguments
    from specsim.staged import execute
    from .fit import HOLD

    tmp.mkdir()
    for f in ("keys", "links"):
        (tmp / (f + ".gz")).write_bytes((TIMING / (f + ".gz")).read_bytes())

    def alter(hold):
        for b in BLOCKS:
            dest = tmp / f"{b}.gz"
            rows = read(TIMING / dest.name)
            for row in rows:
                if hold and row[0].startswith("hold/"):
                    for j in [1, 3, 8] if "/D/" in row[0] else [1]:
                        row[j] *= 101
                elif not hold and row[0] in cell:
                    row[1] += 500000
                    row[3] += 500000
            save(dest, rows)

    alter(True)
    count = 0
    for b in [None, *BLOCKS]:
        v, d, proof = fit(b, tmp)
        if (v, d, proof) != fit(b):
            raise ValueError("parameter leak")
        for f in HOLD:
            for term in ("equal", "tiered"):
                for rule in "ALFU":
                    args = arguments("sensitivity", f, term, rule, v, d)
                    if execute(**args) != execute(**(args | dict(curve=fit(b)[0], fees=fit(b)[1]))):
                        raise ValueError("holdout leak")
                    count += 1
    changed = tmp / "changed"
    changed.mkdir()
    for f in ("keys", "links"):
        (changed / (f + ".gz")).write_bytes((tmp / (f + ".gz")).read_bytes())
    tmp = changed
    v, d, _ = fit()
    args = arguments("sensitivity", HOLD[0], "equal", "U", v, d)
    band = sum(max(r["prompt_tokens"] for r in args["requests"][:2]) > x for x in (8, 16, 24))
    cell = {
        k for k, s, _ in keys() if s["m"] == 2 and sum(max(s["H"]) > x for x in (8, 16, 24)) == band
    }
    alter(False)
    other = fit(None, tmp)[1]

    def probe(fees):
        raw = execute(**(args | dict(fees=fees)))
        return [
            next(e["quote"]["ticks"] for e in raw["events"] if e["event"] == "start"),
            next(e["t_us"] for e in raw["events"] if e["event"] == "release"),
            raw["registrations"][1]["t_us"],
            next(e["shallow"]["T"] for e in raw["events"] if e["event"] == "extension"),
        ]

    a, z = probe(d), probe(other)
    if len(set(j - i for i, j in zip(a, z))) != 1 or a[0] >= z[0]:
        raise ValueError("intervention")
    return dict(
        hold101=count,
        cell=f"D1/2/{band}",
        keys=len(cell),
        before=a,
        after=z,
        changed=[k for k in d if d[k] != other[k]],
    )
