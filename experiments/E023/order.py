"""Reference schedule reconstructed from the masked subset reference, not the role table."""

from collections import Counter
from itertools import permutations
from functools import cache
from random import Random
from pathlib import Path
from .integrity import ROOT, one, exact, check, same, digest
from .reference import derive_case, explain, compare


@cache
def selected():
    data = {}
    for f, i, l, _ in exact(ROOT / "enumeration.gz", 4096, list):
        if (l["d"], l["v"]) == (i["d"] + 2, i["v"] - 1):
            check(f not in data, "duplicate label")
            data[f] = {}
            for rule, row in [("IT", i), ("L", l)]:
                summary, model = derive_case(f, rule, f + "-" + rule)
                v = explain(model, summary)
                v["path"] = digest(v.pop("rounds"))
                same(v, {k: t for k, t in row.items() if k != "raw"}, f)
                data[f][rule] = v
    check(
        len(data) == 92 and (ROOT / "omega.txt").read_text().splitlines() == sorted(data), "selection"
    )
    return data


@cache
def independent():
    items = selected()
    ids = sorted(items)

    def cheaper(f):
        return min(["L", "IT"], key=lambda a: items[f][a]["t"])

    roles = {a: {} for a in "ILHR"}
    for f in ids:
        roles["H"][f] = h = cheaper(f)
        roles["R"][f] = "IT" if h == "L" else "L"
        roles["I"][f] = "IT"
        roles["L"][f] = "L"
    u = list(range(92))
    Random(23000).shuffle(u)
    bias = dict(zip(ids, u))
    positions = Counter()
    adj = Counter()
    allsessions = []
    for sess in range(8):
        labels = ids[:]
        Random(23101 + sess).shuffle(labels)
        parts = []
        for offset in range(0, 92, 23):
            seed = 23001 + sess * 4 + offset // 23
            seq = []
            flip = Random(seed + 200000)
            for f in labels[offset : offset + 23]:
                row = ["ILHR"[(bias[f] + sess + j) % 4] for j in [0, 1, -1, 2]]
                row = row[::-1] if flip.getrandbits(1) else row
                for n in (0, 1):
                    for j, a in enumerate(row):
                        positions[f, a, j] += 1
                        if j:
                            adj[f, row[j - 1], a] += 1
                        seq.append([f, a, n])
                    row.reverse()
            cal = [sorted(one(Path("results/E019/work.gz"))["cal"]) for _ in range(5)]
            rnd = Random(seed + 300000)
            for rep in cal:
                rnd.shuffle(rep)
            parts.append(dict(tables=roles, seed=seed, order=seq, cal=cal))
        allsessions.append(
            dict(
                session=sess + 1, warm=[[k, a] for k in ["8561", "8761"] for a in "ILHR"], blocks=parts
            )
        )
    check(
        len(positions) == 92 * 16
        and len(adj) == 92 * 12
        and set(positions.values()) == set(adj.values()) == {4},
        "balance",
    )
    return allsessions


def validate(plans):
    same(plans, independent(), "assignment")


def formal(folder):
    views = independent()[0]["blocks"][0]["tables"]
    seen = set()
    for name, record in exact(folder / "roles.gz", 368, list):
        f, a = name.split("-")
        check((f, a) not in seen, "duplicate role")
        seen.add((f, a))
        act = views[a][f]
        x, model = derive_case(f, act, name)
        raw = one(folder / "roles" / (name + ".gz"))
        compare(name, raw, model)
        same(
            record,
            [
                dict(
                    category=f,
                    attempts=1,
                    tried=[f],
                    denied=0,
                    lookups=1,
                    reads=[[f, act]],
                    chosen=act,
                    entry=[0, 0],
                    table=digest(views[a]),
                ),
                digest(x),
                digest(raw),
            ],
            name,
        )
    print("reference role simulations", len(seen))


if __name__ == "__main__":
    import sys

    formal(Path(sys.argv[1]))
