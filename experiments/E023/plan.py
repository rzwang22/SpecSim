"""Immutable schedule based on the two original, pre-measurement execution paths."""

from functools import cache
from random import Random
from pathlib import Path
from collections import defaultdict
from experiments.E013.work import save, dump
from .integrity import HERE, ROOT, check, exact, one, same

ARMS = "ILHR"


@cache
def population():
    return {
        f: (i, l)
        for f, i, l, d in exact(ROOT / "enumeration.gz", 4096, list)
        if l["d"] - i["d"] == 2 and l["v"] - i["v"] == -1
    }


@cache
def forecast():
    data = population()
    h = {f: ("IT" if i["t"] < l["t"] else "L") for f, (i, l) in data.items()}
    roles = dict(
        I=dict.fromkeys(h, "IT"),
        L=dict.fromkeys(h, "L"),
        H=h,
        R={f: ("IT" if a == "L" else "L") for f, a in h.items()},
    )
    totals = {
        a: [sum(pair[m[f] == "L"][k] for f, pair in data.items()) for k in ("d", "v", "t")]
        for a, m in roles.items()
    }
    by = defaultdict(list)
    for f, (i, l) in data.items():
        by[i["d"], i["v"], l["d"], l["v"]].append(f)
    stats = []
    total = 0
    for k, fs in sorted(by.items()):
        x, y = [sum(data[f][ix]["t"] for f in fs) for ix in [0, 1]]
        stats.append([len(fs), sum(h[f] == "L" for f in fs), y - x])
        total += min(x, y)
    return dict(
        tables=roles,
        totals=totals,
        calls=16 * sum(x + y for x, y, _ in totals.values()),
        count_gain=total - totals["H"][2],
        by_count=stats,
    )


@cache
def build():
    tables = forecast()["tables"]
    omega = list(population())
    offsets = list(range(len(omega)))
    Random(23000).shuffle(offsets)
    cal = sorted(one(Path("results/E019/work.gz"))["cal"])
    sessions = []
    for s in range(1, 9):
        streams = omega[:]
        Random(23100 + s).shuffle(streams)
        blocks = []
        for j in range(4):
            b = 23001 + 4 * (s - 1) + j
            rng = Random(200000 + b)
            order = []
            for f in streams[j * 23 : (j + 1) * 23]:
                offset = offsets[omega.index(f)] + s - 1
                arms = [ARMS[(x + offset) % 4] for x in (0, 1, 3, 2)]
                if rng.getrandbits(1):
                    arms.reverse()
                for n, seq in enumerate([arms, arms[::-1]]):
                    order.extend([f, a, n] for a in seq)
            rng = Random(300000 + b)
            trials = []
            for _ in range(5):
                trials.append(cal[:])
                rng.shuffle(trials[-1])
            blocks.append(dict(seed=b, tables=tables, order=order, cal=trials))
        sessions.append(
            dict(session=s, blocks=blocks, warm=[[f, a] for f in ("8561", "8761") for a in ARMS])
        )
    return sessions


def write(out):
    from .order import validate

    plans = build()
    validate(plans)
    dump(out / "forecast.json", forecast())
    save(out / "schedule.gz", plans)
    with (out / "order.tsv").open("x") as fp:
        print("session", "block", "rank", "label", "first", "mirror", sep="\t", file=fp)
        for s in plans:
            for p in s["blocks"]:
                for j in range(23):
                    rows = p["order"][j * 8 : (j + 1) * 8]
                    arms = "".join(r[1] for r in rows)
                    print(s["session"], p["seed"], j, rows[0][0], arms[:4], arms[4:], sep="\t", file=fp)


if __name__ == "__main__":
    write(ROOT)
