"""Run the same synthetic counterexamples in a selected checkout, keeping only stable evidence."""
import argparse
from contextlib import redirect_stdout
import csv
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.cwd()))
from experiments.E007.check import check
from experiments.E007.contrast import contrast
from specsim.e007 import run


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def coverage(tmp):
    cfg, out = ROOT / "cases.json", tmp / "out"
    run(cfg, out)
    check(cfg, out)
    contrast(cfg, out)
    with (out / "events.jsonl").open(encoding="utf-8") as f:
        for event in map(json.loads, f):
            if event["event"] in ("gap", "end"):
                yield dict(file="events.jsonl", row=event)
    for name in ("summary.csv", "contrasts.csv", "members.csv", "pairs.csv", "counts.csv"):
        if (out / name).exists():
            for row in read(out / name):
                yield dict(file=name, row=row)
    with (out / "comparisons.jsonl").open(encoding="utf-8") as f:
        for item in map(json.loads, f):
            yield dict(file="comparisons.jsonl", row=item)


PROBES = {"a": coverage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=PROBES)
    with TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
        rows = list(PROBES[parser.parse_args().stage](Path(temp)))
    for row in rows:
        print(json.dumps(row, ensure_ascii=False, sort_keys=True))
