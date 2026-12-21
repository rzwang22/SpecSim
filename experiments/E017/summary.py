"""Readable views of checked tables. Pass a completed output directory."""

from pathlib import Path
from statistics import mean
from collections import Counter
import sys
from experiments.E013.work import FLOWS, read
from .matrix import P, name


def quant(v):
    return [round(mean(v), 6), sorted(v)[(len(v) * 95 - 1) // 100], max(v)]


def show(folder):
    rows = dict(read(folder / "cases.gz"))

    def fetch(r, f, t=0, p="4902", a="orig", g="equal"):
        return rows[name((a, p, t, f, g, r))]

    def diff(r, s, f, **kw):
        x, y = [fetch(q, f, **kw) for q in (r, s)]
        return x["ticks"] - y["ticks"]

    for p in P["prices"] + P["blocks"]:
        for pop, flows in [("all", FLOWS), ("hold", P["hold"])]:
            if pop == "all" and p in P["blocks"]:
                continue
            for r in P["rules"]:
                z = [fetch(r, f, p=p) for f in flows]
                people = [v for x in z for v in x["people"].values()]
                print(
                    "main",
                    p,
                    pop,
                    r,
                    mean(x["ticks"] for x in z),
                    *(quant([x[k] for x in people]) for k in ("ttft", "response")),
                    *[
                        sum(
                            v["state"] == "pass"
                            for f in flows
                            for v in fetch(r, f, p=p, g=g)["people"].values()
                        )
                        for g in P["terms"]
                    ],
                    sum(x["switches"] for x in z),
                )
    for a in P["arrivals"]:
        for t in P["tau"] if a == "orig" else P["jitter"]:
            for r in P["rules"]:
                z = [fetch(r, f, a=a, t=t) for f in FLOWS]
                initial = {i for x in z for i, v in x["people"].items() if v["admit"] == 0}
                sections = [
                    [v for x in z for i, v in x["people"].items() if (i in initial) == first]
                    for first in (True, False)
                ]
                print(
                    "cohort",
                    a,
                    t,
                    r,
                    mean(x["ticks"] for x in z),
                    sum(x["idle"] for x in z),
                    *[sum(x["triggers"][b] for x in z) for b in "ICT"],
                    sum(x["switches"] for x in z),
                    *[
                        [len(s)]
                        + [
                            round(mean(y[k] for y in s), 4)
                            for k in ("wait", "service", "ttft", "response")
                        ]
                        for s in sections
                    ],
                )
            for c in ("IT/L", "C/I", "CT/IT", "IT/A"):
                r, s = c.split("/")
                d = [diff(r, s, f, a=a, t=t) for f in FLOWS]
                gains = {}
                loss = {}
                saved = []
                miss = []
                for f in FLOWS:
                    for g in P["terms"]:
                        x, y = [fetch(j, f, t, a=a, g=g)["people"] for j in (r, s)]
                        for i, u in x.items():
                            v = y[i]
                            if u["state"] != v["state"]:
                                (saved if u["state"] == "pass" else miss).append(g + "." + i)
                            delta = u["ttft"] - v["ttft"]
                            if delta:
                                (loss if delta > 0 else gains)[i] = delta
                print(
                    "contrast",
                    a,
                    t,
                    c,
                    d,
                    sum(d),
                    Counter((v > 0) - (v < 0) for v in d),
                    sum(gains.values()) + sum(loss.values()),
                    gains,
                    loss,
                    saved,
                    miss,
                )
    for c in read(folder / "cross.gz"):
        print("tau", *c)
    for k, d, m in read(folder / "interaction.gz"):
        if k.startswith("orig-4902-0-") and "-equal-" in k:
            print("int", k, d, *m.values())
    for x, y, s, z in read(folder / "forks.gz"):
        if s:
            print("force", x, y, s, rows[x]["ticks"], rows[z]["ticks"], rows[y]["ticks"])


if __name__ == "__main__":
    show(Path(sys.argv[1]))
