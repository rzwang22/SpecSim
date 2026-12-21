"""Deterministic paired observations. Never pool deadline or price replicas."""

from pathlib import Path
from fractions import Fraction
import sys
from experiments.E013.work import read, save
from .matrix import P, name
from .hand import interaction


def difference(x, y):
    delta = {}
    for i, p in x["people"].items():
        q = y["people"][i]
        delta[i] = [p[a] - q[a] for a in ("wait", "service", "ttft", "response", "max_late")] + [
            int(p["state"] == "pass") - int(q["state"] == "pass")
        ]
    return [x[a] - y[a] for a in ("ticks", "switches", "idle")] + [delta]


def tables(out):
    rows = dict(read(out / "cases.gz"))
    pairs = []
    groups = {}
    for case, group, key, *_ in read(out / "manifest.gz"):
        if group == "reverse":
            ref = name(key)
            pairs.append([case, ref, *difference(rows[case], rows[ref])])
        else:
            groups.setdefault(tuple(key[:-1]), {})[key[-1]] = case
    interactions = []
    crossings = []
    for key, group in groups.items():
        for c in P["pairs"]:
            a, b = c.split("/")
            if a in group and b in group:
                x, y = group[a], group[b]
                pairs.append([x, y, *difference(rows[x], rows[y])])
        if len(group) == 7:
            for trigger in "IC":
                data = {k: rows[v] for k, v in group.items()}
                d = interaction({r: v["ticks"] for r, v in data.items()}, trigger)
                m = {
                    i: interaction({r: v["people"][i]["ttft"] for r, v in data.items()}, trigger)
                    for i in data["A"]["people"]
                }
                interactions.append([group[trigger], d, m])
        if key[:3] == ("orig", "4902", 0) and key[-1] == "equal":
            l, it = (rows[group[r]] for r in ("L", "IT"))
            slope = it["switches"]
            crossings.append(
                [
                    key[3],
                    it["ticks"] - l["ticks"],
                    slope,
                    str(Fraction(l["ticks"] - it["ticks"], slope)),
                ]
            )
    for k, v in [("pairs", pairs), ("interaction", interactions), ("cross", crossings)]:
        save(out / (k + ".gz"), v)
        print(k, len(v))


if __name__ == "__main__":
    tables(Path(sys.argv[1]))
