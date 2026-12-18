"""Synthetic E001-R1 probes, runnable against both the baseline and the patch."""

import json
from pathlib import Path

from specsim.e001 import run_case
from specsim.stats import summarize


def extension(stage, target, duration):
    # Read a fresh copy for every probe, including all nested lists and maps.
    data = json.loads(Path("experiments/E001/cases.json").read_text())
    case = next(c for c in data["cases"] if c["case_id"] == "B2")
    workload = data["workloads"][case["workload"]]
    case["duration_us"]["D"] = duration
    case["private_targets"]["R"] = target
    job = {"id": "later", "batch": "after", "stage": "V", "deps": ["D", "V"]}
    if stage == "D":
        job.update(stage="D", parent="ab", token="c")
    elif stage == "fence":
        workload["requests"].append("S")
        workload["initial"]["S"] = ["s"]
        case["private_targets"]["S"] = "s"
        job.update(id="fence", batch="other", members=["S"])
    workload["jobs"].append(job)
    return workload, case


def probe(stage, target, duration):
    workload, case = extension(stage, target, duration)
    events = []
    out = dict(successor=stage, target=target, draft_us=duration)
    try:
        run_case(workload, case, events)
    except ValueError as exc:
        # Preserve the baseline exception and the events preceding it.
        out["error"] = str(exc)
    else:
        row = summarize(events)
        out.update({k: row[k] for k in ("drain_us", "outputs", "pending",
                                        "invalid_draft_us", "invalid_tail_us")})
    keep = {"commit", "release", "invalidate_work", "discard", "cancel"}
    out["trace"] = [[e["t_us"], e["event"], e["work_id"], e.get("reason")] for e in events
                    if e["event"] in keep or e["work_id"] == workload["jobs"][-1]["id"]]
    return out


if __name__ == "__main__":
    for stage in ("D", "V", "fence"):
        for target in (("zxy",) if stage == "fence" else ("zxy", "abc")):
            for duration in (2000, 3000, 5000):
                print(json.dumps(probe(stage, target, duration), separators=(",", ":")))
