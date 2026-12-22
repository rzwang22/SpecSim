"""One registration stream per label. No synthetic shift of release or delivery times."""

import sys
from collections import Counter, defaultdict
from functools import cache
from itertools import product
from pathlib import Path

from experiments.E013.work import save, sha
from experiments.E018.event_check import inspect
from experiments.E018.matrix import TIER, config, stats
from experiments.E019.collect import fresh
from experiments.E019.engine import FLOWS, N, starts
from specsim.priced import execute
from specsim.switching import digest

from .bounds import BLOCKS, study

ARMS = ("A", "L", "IT")


def domain():
    yield from product(FLOWS + N, ARMS, [("P", 0), *product(("R0", "R+"), BLOCKS)], (0, 750, 800, 1700))
    yield from product(N, ARMS[1:], product(("RB", "RS", "Rsep"), BLOCKS), [750])
    for tag, x in zip([("P", 0), *product(("R0", "R+"), BLOCKS)], [1064, 690, 717, 705, 728, 754, 750]):
        yield from product(N, ARMS[1:], [tag], [z for z in (x, x + 1) if z != 750])
    yield from product(N, ARMS, product(["S"], BLOCKS), (0, 750, 800))


def label(f, a, kb, t):
    k, b = kb
    return f"{f}-{a}-{k}-{b}-{t}"


@cache
def split(b):
    p = study()["prices"]
    return {i: v - p["R0" + str(b)][i] for i, v in p["R+" + str(b)].items()}


def trial(f, a, kb, t):
    k, b = kb
    name = label(f, a, kb, t)
    kw = dict(
        secondary={
            f + c: dict(first_budget_us=x, period_us=y) for c, (x, y) in zip("ABCD", TIER, strict=True)
        }
    )
    if b:
        kw.update(
            block=b, replace=("D1", "V"), lookup=study()["prices"][("R0" if k == "S" else k) + str(b)]
        )
        if k == "S":
            kw["decision"] = split(b)
    args = fresh(f, a, t, name, **kw) if f in N else config(f, a, 1994, 1994, t, case=name, **kw)
    raw = execute(**args)
    return raw, stats(raw, {f + c: f + c for c in "ABCD"})


def pairs(cases, jobs):
    for name, x in cases.items():
        if "-IT-" not in name:
            continue
        other = name.replace("-IT-", "-L-")
        keys = {}
        counts = []
        for lab in (name, other):
            c = Counter()
            for _, stage, key, _, d in jobs[lab]:
                if key:
                    if keys.setdefault(key, (stage, d)) != (stage, d):
                        raise ValueError("inconsistent rate")
                    c[key] += 1
            counts.append(c)
        i, l = counts
        rows = [
            [key, s, d, i[key], l[key], min(i[key], l[key]), d * (i[key] - l[key])]
            for key, (s, d) in sorted(keys.items())
        ]
        y = cases[other]
        extra = [x["busy"].get(k, 0) - y["busy"].get(k, 0) for k in ("W", "S")] + [
            x["idle"] - y["idle"]
        ]
        if sum(r[-1] for r in rows) + sum(extra) != x["ticks"] - y["ticks"]:
            raise ValueError("balance")
        yield [name, extra, rows]


def run(out):
    (out / "raw").mkdir(parents=True)
    ix = {}
    cases = {}
    jobs = {}
    ledgers = defaultdict(dict)
    for f, a, (k, b), t in domain():
        name = label(f, a, (k, b), t)
        raw, x = trial(f, a, (k, b), t)
        if name in cases or inspect(raw, ledgers[k]) != x:
            raise ValueError(name)
        r = study()["lines"][("R+" if k == "S" else k) + str(b)][f[0]][a][int(f[1:]) - 1]
        if (
            x["ticks"] != r[0] + t * r[1]
            or x["idle"]
            or any(x["people"][i]["delivery"] != [v + t * m for v, m in d] for i, d in r[7].items())
        ):
            raise ValueError(("affine", name))
        file = out / "raw" / (name + ".gz")
        save(file, [raw])
        ix[name] = [
            sha(file),
            len(raw["events"]),
            len(raw["registrations"]),
            digest(raw["registrations"]),
        ]
        cases[name] = x
        jobs[name] = js = starts(raw)
        if k == "S":
            twin = label(f, a, ("R+", b), t)
            y = cases[twin]
            for field in x.keys() - {"busy", "jobs"}:
                if x[field] != y[field]:
                    raise ValueError((name, field))
            if [u for u in js if u[1] in ("W", "V")] != [u for u in jobs[twin] if u[1] in ("W", "V")]:
                raise ValueError("non-equivalent starts")
        base = label(f, a, ("P", 0), 0)
        if [j[2] for j in js if j[2]] != [j[2] for j in jobs[base] if j[2]]:
            raise ValueError(("keys", name))
    for n, d in [("index", ix), ("cases", cases), ("jobs", jobs)]:
        save(out / (n + ".gz"), d.items())
    save(out / "pairs.gz", pairs(cases, jobs))
    print(len(ix), sum(x[1] for x in ix.values()), sum(x[2] for x in ix.values()))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
