"""Second process. No input-side oracle, fitter or schedule."""

from pathlib import Path
import gzip, json, sys
from specsim.switch_replay import replay, encode


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(("duplicate", k))
        out[k] = v
    return out


def records(path):
    with gzip.open(path, "rt") as f:
        return list(map(json.loads, f))


def checkcase(case, raw, row):
    log = raw["events"]
    actual = replay(log)
    registered = [
        {k: e[k] for k in ("stage", "work_id", "t_us")} for e in log if e["event"] == "create"
    ]
    grants = [e["grant"] for e in log if e["event"] == "receipt"]
    if log[0]["case_id"] != case or encode([registered, grants or None, actual]) != encode(
        [raw["registrations"], raw["plan"], row]
    ):
        raise ValueError((case, "identity or projection"))


def audit(folder):
    stats = unique(records(folder / "cases.gz"))
    count = events = work = 0
    for path in sorted((folder / "raw").iterdir()):
        (raw,) = records(path)
        checkcase(path.stem, raw, stats.pop(path.stem, None))
        count += 1
        events += len(raw["events"])
        work += len(raw["registrations"])
    if stats or not count:
        raise ValueError("coverage")
    print("replay", count, events, work)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
