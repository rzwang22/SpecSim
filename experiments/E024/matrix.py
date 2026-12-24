"""Independent invocation per role. CPU mirrors are not simulation replicas."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
from experiments.E023.entry import Table
from experiments.E023.route import simulate
from experiments.E023.integrity import digest, same, wire, sha, check
from experiments.E013.work import save
from . import schedule, schedule_ref


def trial(s, f, a, table):
    lookup, raw, record = simulate(f, f, f"{s}-{f}-{a}", Table(table))
    return dict(lookup=lookup, raw=raw, record=record)


def issue(arg):
    s, f, a, table, out = arg
    x = trial(s, f, a, table)
    name = f"{s}-{f}-{a}.gz"
    save(out / name, [x])
    row = x["record"]
    return [
        s,
        f,
        a,
        sha(out / name),
        digest(x["raw"]["events"]),
        digest(x["raw"]["registrations"]),
        x["lookup"],
        *[row[k] for k in ("events", "jobs", "d", "v", "t")],
    ]


def matrix(out, plans):
    folder = out / "raw"
    folder.mkdir()
    todo = [
        (p["session"], f, a, b["tables"][a], folder)
        for p in plans
        for b in p["blocks"]
        for f, a, n in b["order"]
        if n == 0
    ]
    check(len(todo) == 3312, "sim count")
    with ProcessPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(issue, todo, chunksize=16))
    save(out / "index.gz", rows)
    totals = schedule.report(plans)["totals"]
    for s, table in enumerate(totals, 1):
        for a, expected in table.items():
            same(
                [sum(t[i] for t in rows if t[0] == s and t[2] == a) for i in (-3, -2, -1)],
                expected,
                "engine cost",
            )
    print(
        "Engine.run and event replay",
        len(rows),
        sum(x[7] for x in rows),
        sum(x[8] for x in rows),
        flush=True,
    )


def generate(out):
    out.mkdir(parents=True)
    seq = schedule.build()
    schedule_ref.validate(seq)
    schedule.write(out, seq)
    matrix(out, seq)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
