"""Replay event bytes only and compare its answer with the published projections."""

import gzip, json, sys
from pathlib import Path
from specsim.staged_replay import replay, encode


def records(path):
    with gzip.open(path, "rt") as f:
        return list(map(json.loads, f))


def audit(out):
    stats = {}
    for key, row in records(out / "tables/cases.gz"):
        if key in stats:
            raise ValueError(("duplicate", key))
        stats[key] = row
    count = work = events = 0
    for p in sorted((out / "raw").glob("*.gz")):
        (raw,) = records(p)
        log = raw["events"]
        row = replay(log)
        case = log[0]["case_id"]
        if encode(row) != encode(stats.pop(case, None)):
            raise ValueError((case, "projection"))
        count += 1
        events += len(log)
        work += sum(x["count"] for x in row["physical_jobs"].values())
    if stats or not count:
        raise ValueError("coverage")
    print("replay", count, events, work)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
