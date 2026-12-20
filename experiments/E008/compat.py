"""Compare every shared event and real registration against the zero-time predecessor."""

import json
from pathlib import Path
import sys


def compare(directory, legacy=Path("results/E007")):
    def read(path):
        with path.open(encoding="utf-8") as stream:
            return [json.loads(line) for line in stream]

    old = read(legacy / "events.jsonl")
    current = read(directory / "events.jsonl")
    for row in old:
        if row["event"] == "scenario":
            row.pop("order")
    for row in current:
        if row["event"] == "scenario":
            row.pop("protocol")
        if row["event"] == "arrival":
            row.pop("rank")

    def count(a, b):
        return sum(
            json.dumps(x, sort_keys=True) != json.dumps(y, sort_keys=True) for x, y in zip(a, b, strict=True)
        )

    regs = read(directory / "registrations.jsonl")
    before = read(legacy / "registrations.jsonl")
    return dict(
        trials=len(set(e["case_id"] for e in old)),
        events=len(old),
        registrations=len(before),
        different_events=count(old, current),
        different_registrations=count(before, regs),
    )


if __name__ == "__main__":
    report = compare(Path(sys.argv[1]))
    print(json.dumps(report, sort_keys=True))
    if report["different_events"] or report["different_registrations"]:
        raise SystemExit("nonzero projection differences")
