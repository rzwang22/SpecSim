"""Compact observed trajectories for C. No predictions used to drive execution."""

import json
from collections import defaultdict, Counter
from pathlib import Path
import sys
from specsim.online import simulate
from specsim.forest_plan import normalize, plans
from specsim.service import observe


def anchor(tag, log, calls):
    events = defaultdict(list)
    for e in log:
        events[e["event"]].append(e)
    assert calls == [{k: e[k] for k in ("stage", "work_id", "t_us")} for e in events["start"]]
    jobs = events["start"]
    verify = [j["execution"] for j in jobs if j["stage"] == "V"]
    fee = Counter()
    for j in jobs:
        fee[j["stage"]] += j["duration_us"]
    times = defaultdict(list)
    for e in events["commit"]:
        times[e["request_id"]].extend([e["t_us"]] * len(e["tokens"]))
    accepted = [{} for _ in events["step"]]
    for e in events["accept"]:
        accepted[e["step"] - 1][e["request_id"]] = e["path"]
    weights = []
    sync = [e["t_us"] for e in events["sync"]]
    for s in events["select"]:
        a = s["analysis"]
        if "choices" in a:
            row = a["choices"][a["chosen"]]
            assert row["C"] == sync[s["step"] - 1] and row["L"] == s["rows"]
            weights.append(row["W"])
    ok = [r["request_id"] for r in observe(log)["slo_requests"] if r["prefix_ok"]]
    return dict(
        tag,
        events=len(log),
        jobs=len(calls),
        actions=[e["a"] for e in events["decision"]],
        sync=sync,
        times=dict(times),
        busy=dict(fee),
        logical=[v["L"] for v in verify],
        physical=[v["P"] for v in verify],
        picks=[[[p["request_id"], p["path"]] for p in s["picks"]] for s in events["select"]],
        W=weights,
        matches=accepted,
        accepted=len(events["accept"]),
        ok=ok,
        passed=len(ok),
    )


def scan(doc):
    for tag, args in plans(normalize(json.dumps(doc))):
        jobs = []
        log = simulate(**args, registrations=jobs)
        assert log[-1]["covered"] and log == simulate(**args, reverse=True)
        yield anchor(tag, log, jobs)


if __name__ == "__main__":
    doc = json.loads(Path(__file__).with_name("cases.json").read_bytes())
    with Path(sys.argv[1]).open("x") as f:
        for row in scan(doc):
            f.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
