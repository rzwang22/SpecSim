"""Consume event bytes and claimed output only, including the actual registration ledger."""

from pathlib import Path
import sys
from experiments.E017.event_check import unique, records
from experiments.E018.event_check import inspect
from specsim.priced_replay import encode, require


def run(folder):
    ledger = {}
    total = jobs = events = 0
    for g in "ABC":
        p = folder / g
        cases = unique(records(p / "cases.gz"))
        for h in sorted((p / "raw").iterdir()):
            (x,) = records(h)
            require(h.stem == x["events"][0]["case_id"], "identity")
            require(encode(cases.pop(h.stem, None)) == encode(inspect(x, ledger)), h.stem)
            total += 1
            jobs += len(x["registrations"])
            events += len(x["events"])
        require(not cases, "coverage")
    print("event-only", total, events, jobs, len(ledger))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
