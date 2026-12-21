"""Re-render business evidence after independent input and event checks."""

import sys
from pathlib import Path
from statistics import mean
from experiments.E013.work import read
from .matrix import P, vector, key, label, sub, divergence


def summary(out):
    cases = dict(read(out / "cases.gz"))

    def pair(f, d=1994, t=0, a="orig", j=0, m="P"):
        return [cases[label(key(f, r, d, d, t, a, j, m))] for r in ("IT", "L")]

    def delta(*args):
        x, y = pair(*args)
        return sub(vector(x), vector(y))

    def total(group, *args):
        return list(map(sum, zip(*(delta(i, *args) for i in group))))

    flows = P["flows"]
    for d, t in [(d, 0) for d in P["d"]] + [(1994, t) for t in P["tau"]]:
        print("anchor", d, t, *total(flows, d, t))
    for f in flows:
        print("omit", f, *total([i for i in flows if i != f]))
    for r in ["A", "L", "I", "T", "IT"]:
        print(
            "control",
            r,
            *map(sum, zip(*(vector(cases[label(key(f, r, 1994, 1994, 0))]) for f in flows))),
        )
    for ident, links, eff, diff in read(out / "boxes.gz"):
        print("box", *ident, [cases[k]["ticks"] for k in links], eff, diff)
    print(
        "sensitivity columns: arrival rotation d tau first-flow delta[D,F,R,equal,tiered] wins/ties/losses concentration worst-TTFT worst-response"
    )
    for a, j in [("spread", 0), ("gap", 0), *(("orig", j) for j in P["rotate"])]:
        for d in [1469, 1994]:
            for t in [0, 500]:
                for group in P["groups"] if j else [flows]:
                    arg = (d, t, a, j)
                    z = [delta(i, *arg)[0] for i in group]
                    u = [abs(x) for x in z]
                    people = [
                        (x["sources"][i], p, y["people"][i])
                        for f in group
                        for x, y in [pair(f, *arg)]
                        for i, p in x["people"].items()
                    ]
                    print(
                        "sensitivity",
                        a,
                        j,
                        d,
                        t,
                        group[0],
                        total(group, *arg),
                        [sum(x < 0 for x in z), z.count(0), sum(x > 0 for x in z)],
                        round(max(u) / sum(u), 4) if sum(u) else None,
                        *[max((p[k] - q[k], i) for i, p, q in people) for k in ("ttft", "response")],
                    )
                if a != "orig" and t:
                    for r, ix in [("IT", 0), ("L", 1)]:
                        runs = [(f, pair(f, d, 0, a)[ix], pair(f, d, t, a)[ix]) for f in flows]
                        print(
                            "change",
                            a,
                            d,
                            r,
                            "W",
                            sum(y["busy"]["W"] for f, x, y in runs),
                            "idle",
                            sum(y["idle"] - x["idle"] for f, x, y in runs),
                            "first",
                            [(f, divergence(x, y)) for f, x, y in runs if divergence(x, y)],
                        )


if __name__ == "__main__":
    summary(Path(sys.argv[1]))
