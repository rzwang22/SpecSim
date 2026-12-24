"""Standard-library reconstruction from the original eight-session cohort."""

from collections import defaultdict
from functools import cache
import hashlib, random
from pathlib import Path
from .train_ref import train
from experiments.E023.integrity import one, same, digest
from experiments.E023.reference import verify


@cache
def build():
    data = train()
    labels = sorted(data["rows"])
    groups = defaultdict(list)

    def rank(tag, key):
        return hashlib.sha256(b"E024/" + tag + b"/" + key.encode()).digest(), key

    for f in sorted(labels, key=lambda k: rank(b"quota", k)):
        groups[data["rows"][f]["group"]].append(f)
    regions = sorted(labels, key=lambda k: rank(b"slot", k))
    keys = one(Path("results/E019/work.gz"))["cal"]
    seq = []
    for s in range(1, 7):
        q = {}
        for members in groups.values():
            count = sum(data["tables"]["T"][k] == "IT" for k in members)
            for i, f in enumerate(members):
                q[f] = "IT" if (i - (s - 1) * count) % len(members) < count else "L"
        roles = {**data["tables"], "Q": q}
        permutation = labels[:]
        random.Random(24100 + s).shuffle(permutation)
        blocks = []
        for j in range(0, 92, 23):
            seed = 23997 + 4 * s + j // 23
            rng = random.Random(seed + 300000)
            cal = []
            for rep in range(5):
                trial = sorted(keys)
                rng.shuffle(trial)
                cal.append(trial)
            run = []
            for key in permutation[j : j + 23]:
                shift = (regions.index(key) + s - 1) % 6
                rotated = "ILHCTQ"[shift:] + "ILHCTQ"[:shift]
                for idx, c in enumerate((0, 1, -1, 2, -2, 3, 3, -2, 2, -1, 1, 0)):
                    run.append([key, rotated[c], idx // 6])
            blocks.append(dict(order=run, seed=seed, cal=cal, tables=roles))
        seq.append(
            dict(session=s, blocks=blocks, warm=[[k, a] for k in ("8561", "8761") for a in "ILHCTQ"])
        )
    return seq


def validate(seq):
    same(build(), seq, "rederived order")


def inspect(x, s, f, a):
    table = build()[s - 1]["blocks"][0]["tables"][a]
    mode = table[f]
    same(
        x["lookup"],
        dict(
            category=f,
            table=digest(table),
            chosen=mode,
            reads=[[f, mode]],
            entry=[0, 0],
            attempts=1,
            tried=[f],
            denied=0,
            lookups=1,
        ),
        "observed route",
    )
    verify(x["raw"], x["record"], f, mode, f"{s}-{f}-{a}")


def audit(out):
    from experiments.E023.integrity import exact, sha, check, wire
    from concurrent.futures import ProcessPoolExecutor

    labels = []
    for s in build():
        for part in s["blocks"]:
            labels.extend((s["session"], f, a) for f, a, m in part["order"] if m == 1)
    planned = [
        (s["session"], f, a)
        for s in build()
        for part in s["blocks"]
        for f, a, m in part["order"]
        if not m
    ]
    same(sorted(labels), sorted(planned), "mirror identities")
    same(list(exact(out / "schedule.gz", 6)), build(), "full schedule")
    check((out / "training.json").read_bytes() == wire(train()) + b"\n", "training bytes")
    tasks = []
    for x, name in zip(exact(out / "index.gz", 3312, list), planned, strict=True):
        s, f, a = name
        same(x[:3], list(name), "run identity")
        path = out / "raw" / f"{s}-{f}-{a}.gz"
        tasks.append((path, x, build()[s - 1]["blocks"][0]["tables"][a]))
    same(
        {p.name: 1 for p in (out / "raw").iterdir()},
        {p.name: 1 for p, _, _ in tasks},
        "simulation files",
    )
    with ProcessPoolExecutor(max_workers=5) as pool:
        n = sum(pool.map(check_file, tasks, chunksize=16))
    print("standard library reference", n, flush=True)


def check_file(args):
    from experiments.E023.integrity import sha

    path, row, table = args
    x = one(path)
    s, f, a = row[:3]
    rule = table[f]
    lookup = dict(
        category=f,
        chosen=rule,
        entry=[0, 0],
        table=digest(table),
        reads=[[f, rule]],
        lookups=1,
        attempts=1,
        tried=[f],
        denied=0,
    )
    same(x["lookup"], lookup, "lookup")
    verify(x["raw"], x["record"], f, rule, f"{s}-{f}-{a}")
    same(
        row[3:],
        [
            sha(path),
            digest(x["raw"]["events"]),
            digest(x["raw"]["registrations"]),
            lookup,
            *[x["record"][k] for k in ("events", "jobs", "d", "v", "t")],
        ],
        path.name,
    )
    return 1


if __name__ == "__main__":
    import sys

    audit(Path(sys.argv[1]))
