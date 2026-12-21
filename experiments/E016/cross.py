"""Random interleavings preserve two declared subtrees for each of two requests."""

from random import Random
from .probe import inject, admit


def check():
    rng = Random(16016)
    for bad in (False, True):
        stats = [0, 0]
        for j in range(35):
            x = inject()
            rows = x["events"]
            original = rows[37:47]
            group = [original[:5], original[5:]]
            for seq in group:
                if rng.randrange(2):
                    seq[1:] = seq[3:] + seq[1:3]
            if bad:
                group[0][1], group[0][2] = group[0][2], group[0][1]
            for k in range(37, 47):
                rows[k] = rng.choice([v for v in group if v]).pop(0)
                rows[k]["seq"] = k + 1
            for i in (0, 1):
                stats[i] += admit(x, i)
        print("cross-request", bad, "accepted", stats)
        if stats != [0 if bad else 35] * 2:
            raise ValueError(stats)


if __name__ == "__main__":
    check()
