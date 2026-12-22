"""Reproducible, mirrored, position-balanced assignment, independent of outcomes."""

from random import Random
from itertools import product
from experiments.E013.work import read
from .mapping import N, ARMS, ROOT

ARMS4 = (*ARMS, "H")
REPS = ("ALIH ALHI AILH IAHL IHAL HAIL", "AIHL AHLI AHIL HALI HLAI HIAL")


def schedules():
    keys = sorted(read(ROOT.parent / "E019/work.gz")[0]["cal"])
    sessions = []
    for s, raw in enumerate(REPS, 1):
        reps = raw.split()
        rng = Random(21000 + s)
        rng.shuffle(reps)
        base = list(N)
        rng.shuffle(base)
        blocks = []
        for k in range(6):
            seed = 21001 + 6 * (s - 1) + k
            flows = list(N)
            Random(seed + 10000).shuffle(flows)
            bits = Random(seed + 20000)
            order = []
            for f in flows:
                a = reps[(base.index(f) + k) % 6]
                if bits.getrandbits(1):
                    a = a[::-1]
                order.extend(
                    [[f, "IT" if arm == "I" else arm, j // 4] for j, arm in enumerate(a + a[::-1])]
                )
            cal = []
            shuffle = Random(seed + 30000)
            for _ in range(5):
                cal.append(keys[:])
                shuffle.shuffle(cal[-1])
            blocks.append(dict(seed=seed, order=order, cal=cal))
        sessions.append(dict(session=s, warm=[list(u) for u in product(N[:2], ARMS4)], blocks=blocks))
    return sessions
