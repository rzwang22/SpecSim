"""Compare full R1 probes, exposing exact message changes for already-rejected records."""

from pathlib import Path
import json
import sys


def compare(old, current):
    for name in ("b-final.jsonl", "c3-after.jsonl"):
        before = (old / name).read_bytes().splitlines()
        after = (current / name).read_bytes().splitlines()
        for a, b in zip(map(json.loads, before), map(json.loads, after), strict=True):
            for side in ("audit", "replay"):
                was, now = a.pop(side), b.pop(side)
                if was != now:
                    if "ok" in (was, now) or b["case"] not in now or "seq" not in now:
                        raise ValueError(f"{name} {b['change']} changed decision or lost context")
                    yield dict(file=name, change=b["change"], side=side, before=was, after=now)
            if json.dumps(a, sort_keys=True) != json.dumps(b, sort_keys=True):
                raise ValueError(f"{name} changed probe inputs or tables for {a['change']}")


if __name__ == "__main__":
    for row in compare(Path(sys.argv[1]), Path(sys.argv[2])):
        print(json.dumps(row, sort_keys=True))
