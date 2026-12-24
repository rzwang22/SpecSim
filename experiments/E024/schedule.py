"""Prospective randomized order and within-count rotations."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from experiments.E023.integrity import one, check, same, digest, wire
from experiments.E023.plan import population
from experiments.E013.work import save
from .fit import train

ARMS = "ILHCTQ"
ROOT = Path("results/E024")


def ordered(seq, tag):
    return sorted(seq, key=lambda f: (sha256(f"E024/{tag}/{f}".encode("ascii")).hexdigest(), f))


def build():
    tr = train()
    cal = sorted(one(Path("results/E019/work.gz"))["cal"])
    fs = sorted(tr["rows"])
    slots = {f: i for i, f in enumerate(ordered(fs, "slot"))}
    out = []
    for s in range(6):
        q = dict.fromkeys(fs, "L")
        for g, stat in tr["groups"].items():
            group = ordered([f for f in fs if tr["rows"][f]["group"] == g], "quota")
            k = stat["T"]
            for j in range(k):
                q[group[(s * k + j) % len(group)]] = "IT"
        roles = dict(tr["tables"], Q=q)
        labels = fs.copy()
        Random(24101 + s).shuffle(labels)
        blocks = []
        for j in range(4):
            order = []
            for f in labels[j * 23 : (j + 1) * 23]:
                row = [ARMS[(slots[f] + s + o) % 6] for o in [0, 1, 5, 2, 4, 3]]
                for m, items in enumerate([row, row[::-1]]):
                    order.extend([f, a, m] for a in items)
            b = 24001 + 4 * s + j
            shuffler = Random(300000 + b)
            rounds = [cal.copy() for _ in range(5)]
            for r in rounds:
                shuffler.shuffle(r)
            blocks.append(dict(seed=b, tables=roles, order=order, cal=rounds))
        out.append(
            dict(session=s + 1, warm=[[f, a] for f in ["8561", "8761"] for a in ARMS], blocks=blocks)
        )
    return out


def validate(seq):
    same(seq, build(), "production plan")


def report(seq):
    pos = Counter()
    edges = Counter()
    seams = Counter()
    between = Counter()
    totals = []
    diff = []
    q = []
    frequencies = Counter()
    for plan in seq:
        prev = None
        tables = plan["blocks"][0]["tables"]
        sums = {a: [0, 0, 0] for a in ARMS}
        q.append(tables["Q"])
        diff.append(sum(tables["Q"][f] != v for f, v in tables["T"].items()))
        frequencies.update(f for f, v in tables["Q"].items() if v == "IT")
        for block in plan["blocks"]:
            for j, (f, a, n) in enumerate(block["order"]):
                pos[f, a, j % 6] += 1
                if j % 6:
                    edges[f, prev, a] += 1
                elif n:
                    seams[prev + a] += 1
                elif prev:
                    between[prev + a] += 1
                prev = a
                if not n:
                    rec = population()[f][tables[a][f] == "L"]
                    for k, item in enumerate(("d", "v", "t")):
                        sums[a][k] += rec[item]
        totals.append(sums)
    check(
        len(pos) == 3312 and len(edges) == 2760 and set(pos.values()) == set(edges.values()) == {2},
        "balance",
    )
    tr = train()
    return dict(
        cells=[len(pos), len(edges)],
        seams=seams,
        between=between,
        totals=totals,
        diff=diff,
        calls=[2 * sum(t[a][i] for t in totals for a in ARMS) for i in (0, 1)],
        exposure={
            g: dict(Counter(str(frequencies[f]) for f, x in tr["rows"].items() if x["group"] == g))
            for g in tr["groups"]
        },
        hashes=dict({a: digest(m) for a, m in tr["tables"].items()}, Q=digest(q)),
    )


def write(out, plans):
    save(out / "schedule.gz", plans)
    (out / "training.json").write_bytes(wire(train()) + b"\n")
    (out / "forecast.json").write_bytes(wire(report(plans)) + b"\n")
    with (out / "order.tsv").open("x") as fp:
        print("session", "block", "rank", "flow", "first", "mirror", "Q", sep="\t", file=fp)
        for p in plans:
            for b in p["blocks"]:
                for i in range(23):
                    row = b["order"][12 * i : 12 * i + 12]
                    f = row[0][0]
                    seq = "".join(a for _, a, _ in row)
                    print(
                        p["session"],
                        b["seed"],
                        i,
                        f,
                        seq[:6],
                        seq[6:],
                        b["tables"]["Q"][f],
                        file=fp,
                        sep="\t",
                    )
