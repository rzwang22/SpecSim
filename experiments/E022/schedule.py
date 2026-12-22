"""Outcome-free assignment to whole streams."""

from functools import cache
from random import Random
from itertools import combinations
from pathlib import Path
from .format import N, ARMS, one
from experiments.E021.mapping import freeze


def orbits():
    def label(t):
        return min(tuple(sorted((i + j) % 8 for i in t)) for j in range(8))

    return sorted({label(u) for u in combinations(range(8), 3)})


@cache
def schedule():
    groups = orbits()
    Random(22000).shuffle(groups)
    h = freeze()["two"]
    keys = sorted(one(Path("results/E019/work.gz"))["cal"])
    sessions = []
    for s, g in enumerate(groups, 1):
        turns = list(range(8))
        offsets = turns[:]
        Random(22100 + s).shuffle(turns)
        Random(22200 + s).shuffle(offsets)
        blocks = []
        for j, t in enumerate(turns):
            b = 22001 + (s - 1) * 8 + j
            chosen = sorted(N[(i + t) % 8] for i in g)
            streams = list(N)
            Random(100000 + b).shuffle(streams)
            flips = Random(200000 + b)
            order = []
            shifts = [(v + j) % 4 for v in offsets]
            for f in streams:
                seq = [ARMS[(shifts[N.index(f)] + r) % 4] for r in (0, 1, 3, 2)]
                if flips.getrandbits(1):
                    seq.reverse()
                order.extend([f, a, k // 4] for k, a in enumerate(seq + seq[::-1]))
            cal = []
            rng = Random(300000 + b)
            for _ in range(5):
                cal.append(keys[:])
                rng.shuffle(cal[-1])
            tables = dict(
                I=dict.fromkeys(N, "IT"),
                L=dict.fromkeys(N, "L"),
                H=dict(h),
                Q={f: "L" if f in chosen else "IT" for f in N},
            )
            blocks.append(
                dict(
                    seed=b,
                    rotation=t,
                    shifts=shifts,
                    chosen=chosen,
                    tables=tables,
                    order=order,
                    cal=cal,
                )
            )
        sessions.append(
            dict(
                session=s,
                representative=list(g),
                offsets=offsets,
                blocks=blocks,
                warm=[[f, a] for f in N[:2] for a in ARMS],
            )
        )
    return sessions


def small(path):
    with path.open("x") as f:
        print("session", "block", "orbit", "rotation", "Q_L", "first_half_by_flow", sep="\t", file=f)
        for row in schedule():
            for b in row["blocks"]:
                line = b["order"]
                label = " ".join(
                    line[i][0] + "-" + "".join(x[1] for x in line[i : i + 4])
                    for i in range(0, len(line), 8)
                )
                print(
                    row["session"],
                    b["seed"],
                    "".join(map(str, row["representative"])),
                    b["rotation"],
                    ",".join(b["chosen"]),
                    label,
                    sep="\t",
                    file=f,
                )
