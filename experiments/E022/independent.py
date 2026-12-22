"""Regenerate assignments and expected physical work without importing production."""

from itertools import combinations
from random import Random
from collections import Counter
from pathlib import Path
import subprocess
from functools import cache
from experiments.E019.reference import Cost, derive, describe, compare
from .format import N, require, same, one, read, sha, canon
from hashlib import sha256

PRE = "6ebe4f9da91bb4140e06670b04a4a9d013527609"


@cache
def prices():
    path = Path("results/E020/forecast.tsv")
    blob = subprocess.check_output(["git", "show", PRE + ":" + str(path)])
    require(path.read_bytes() == blob, "P identity")
    head, *lines = blob.decode().splitlines()
    same(head.split("\t"), ["tariff", "block", "flow", "A", "L", "IT"], "P header")
    v = {}
    for row in lines:
        t, b, f, _, l, i = row.split("\t")
        if (t, b) == ("P", "0"):
            require(f not in v, "duplicate forecast")
            v[f] = {"L": int(l), "IT": int(i)}
    require(set(v) == set(N), "P domain")
    return v


@cache
def independent():
    counts = Counter()
    joint = Counter()
    eq = Counter()
    original = prices()
    h = {f: "IT" if pair["IT"] < pair["L"] else "L" for f, pair in original.items()}
    representatives = "012 013 014 015 016 024 025".split()
    Random(22000).shuffle(representatives)
    planned = []
    keys = sorted(one(Path("results/E019/work.gz"))["cal"])
    roles = "ILHQ"
    for s, code in enumerate(representatives, 1):
        group = [int(x) for x in code]
        shift, rotation = list(range(8)), list(range(8))
        Random(s + 22200).shuffle(shift)
        Random(s + 22100).shuffle(rotation)
        blocks = []
        position, adjacent, placed = Counter(), Counter(), Counter()
        for j, r in enumerate(rotation):
            b = 21993 + 8 * s + j
            subset = tuple(sorted(N[(r + u) % len(N)] for u in group))
            counts[subset] += 1
            joint.update(combinations(subset, 2))
            placed.update(subset)
            tables = {k: {} for k in roles}
            starts = []
            for i, f in enumerate(N):
                starts.append((shift[i] + j) % 4)
                tables["L"][f] = "L"
                tables["I"][f] = "IT"
                tables["Q"][f] = "L" if f in subset else "IT"
                tables["H"][f] = h[f]
                eq[h[f], tables["Q"][f]] += 1
            require(Counter(starts) == dict.fromkeys(range(4), 2), "translations")
            flow_order = list(range(8))
            Random(b + 100000).shuffle(flow_order)
            flips = Random(b + 200000)
            lines = []
            for i in flow_order:
                head = starts[i]
                a = [roles[(head + n) % 4] for n in [0, 1, -1, 2]]
                for rep in range(2):
                    if rep == 0:
                        if flips.getrandbits(1):
                            a.reverse()
                    else:
                        a.reverse()
                    position.update((i, u, x) for u, x in enumerate(a))
                    adjacent.update((i, x, y) for x, y in zip(a, a[1:]))
                    lines.extend([[N[i], x, rep] for x in a])
            rng = Random(b + 300000)
            cal = [keys[:] for _ in range(5)]
            for line in cal:
                rng.shuffle(line)
            blocks.append(
                dict(
                    tables=tables,
                    rotation=r,
                    seed=b,
                    cal=cal,
                    chosen=list(subset),
                    order=lines,
                    shifts=starts,
                )
            )
        require(len(position) == 128 and set(position.values()) == {4}, "positions")
        require(len(adjacent) == 96 and set(adjacent.values()) == {4}, "adjacency")
        require(placed == dict.fromkeys(N, 3), "session quota")
        planned.append(
            dict(
                session=s,
                blocks=blocks,
                offsets=shift,
                representative=group,
                warm=[[f, k] for f in N[:2] for k in roles],
            )
        )
    require(
        counts == dict.fromkeys(combinations(N, 3), 1)
        and joint == dict.fromkeys(combinations(N, 2), 6),
        "finite design",
    )
    require(
        eq["L", "IT"] == eq["IT", "L"] == 105 and eq["L", "L"] + eq["IT", "IT"] == 238, "directions"
    )
    return planned


def assignment(plan):
    same(plan, independent(), "schedule or role binding")


def expect(f, rule, key):
    invoice = Cost(f, 0, 0, "R", None)
    x, _, events = derive(("4902", f, "equal", rule), key, switch=invoice)
    return describe(x, events, invoice, "orig")


def simulations(out):
    index = {}
    for key, row in read(out / "simulation.gz"):
        require(key not in index, "reused simulation")
        index[key] = row
    n = jobs = events = 0
    for s in independent():
        for b in s["blocks"]:
            for a in "ILHQ" if b["seed"] == 22001 else "Q":
                m = b["tables"][a]
                for f in N:
                    k = f + "-" + a + (str(b["seed"]) if a == "Q" else "")
                    path = out / "raw" / (k + ".gz")
                    raw = one(path)
                    x, model = expect(f, m[f], k)
                    compare(k, raw, model)
                    stamp = dict(
                        category=f,
                        table=sha256(canon(m)).hexdigest(),
                        chosen=m[f],
                        entry=[0, 0],
                        reads=[[f, m[f]]],
                        lookups=1,
                    )
                    jobs += len(model["registrations"])
                    events += len(model["events"])
                    n += 1
                    same(
                        index.pop(k),
                        [
                            stamp,
                            x["ticks"],
                            len(raw["events"]),
                            len(raw["registrations"]),
                            sha256(canon(x)).hexdigest(),
                            sha(path),
                        ],
                        k,
                    )
                    if a in "IL":
                        same(x["ticks"], prices()[f][m[f]], "P")
    require(not index and len(list((out / "raw").iterdir())) == n == 472, "coverage")
    print("input reference", n, events, jobs)


if __name__ == "__main__":
    import sys

    simulations(Path(sys.argv[1]))
