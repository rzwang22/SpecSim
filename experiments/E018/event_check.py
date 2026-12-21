"""Only events plus registration ledger and reported projections. No external oracle."""

from pathlib import Path
import sys
from experiments.E017.event_check import records, unique
from specsim.priced_replay import replay, encode, require


def inspect(raw, ledger):
    log = raw["events"]
    actual = replay(log, ledger)
    reg = [
        dict(stage=e["stage"], work_id=e["work_id"], t_us=e["t_us"])
        for e in log
        if e["event"] == "create"
    ]
    require(encode([raw["registrations"], raw["plan"]]) == encode([reg, None]), "physical ledger")
    return actual


def audit(folder):
    rows = unique(records(folder / "cases.gz"))
    ledger = {}
    events = jobs = 0
    for p in sorted((folder / "raw").iterdir()):
        (x,) = records(p)
        require(p.stem == x["events"][0]["case_id"], "run key")
        require(encode(rows.pop(p.stem, None)) == encode(inspect(x, ledger)), p.stem)
        events += len(x["events"])
        jobs += len(x["registrations"])
    require(not rows and jobs > 0, "coverage")
    for second, end, x in records(folder / "hand.gz"):
        require(
            inspect(x, ledger)["ticks"] == end
            and next(e["t_us"] for e in x["events"] if e["event"] == "sync" and e["step"] == 2)
            == second,
            "small case",
        )
    print("event-only", events, jobs, len(ledger))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
