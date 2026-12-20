"""Field-level accounting of the shared formal ledgers and analysis outputs."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys


def overlap(old, new):
    audit = {}
    for name in ("works", "steps", "requests", "summary", "allocations", "candidates", "contrasts", "quotes"):
        file = name+".csv"
        with (old / file).open(encoding="utf-8", newline="") as a, (new / file).open(
                encoding="utf-8", newline="") as b:
            left, right = csv.reader(a, strict=True), csv.reader(b, strict=True)
            fields = next(left)
            if fields != next(right) or len(set(fields)) != len(fields):
                raise ValueError(f"{file} schema")
            matches = dict.fromkeys(fields, 0)
            rows = 0
            for rows, (before, after) in enumerate(zip(left, right, strict=True), 1):
                for field, x, y in zip(fields, before, after, strict=True):
                    if x != y:
                        raise ValueError(f"{file} record {rows} column {field}")
                    matches[field] += 1
            audit[file] = dict(rows=rows, matched=matches, cells=sum(matches.values()))
    for file in ("events.jsonl", "registrations.jsonl", "comparisons.jsonl", "hindsight.jsonl", "effective.json"):
        audit[file] = {}
    for file, entry in audit.items():
        left, right = (old / file).read_bytes(), (new / file).read_bytes()
        if left != right:
            raise ValueError(f"{file} bytes")
        if file.endswith(".jsonl"):
            entry["rows"] = len(left.splitlines())
        entry["sha256"] = sha256(right).hexdigest()
    return audit


if __name__ == "__main__":
    print(json.dumps(overlap(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True, indent=2))
