import csv
import json
from pathlib import Path

import pytest

from specsim.batches import simulate
from specsim.e004 import trials
from test_e004_protocol import pair

CONFIG = Path("experiments/E004/cases.json")


def test_physical_and_logical_ledgers():
    from specsim.batch_stats import replay

    works, steps, requests, total = replay(simulate(pair(), mode="dual", d=7, v=3, x=1, y=1))
    assert (len(works), len(steps), len(requests)) == (16, 4, 2)
    assert [s["sync_us"] for s in steps] == [15, 23, 31, 36]
    assert [r["first_commit_us"] for r in requests] == [15, 23]
    assert [r["last_commit_us"] for r in requests] == [31, 36]
    assert total["sync_wait_us"] == 9 and total["drain_us"] == 36
    assert total["dv_overlap_us"] == 9 and total["dy_overlap_us"] == 3
    assert total["output_tokens"] == 8 and total["rows"] == 8
    assert [total[s + "_busy_us"] for s in "DVXY"] == [28, 12, 4, 4]
    assert all(total[s + "_calls"] == 4 for s in "DVXY")
    assert float(total["tokens_per_s"]) == pytest.approx(8e6/36)


@pytest.mark.parametrize("fault", ["member", "foreign", "charge", "return", "root", "producer",
                                   "rows", "sync", "verdict", "swap", "commit", "missing", "node",
                                   "position", "release", "budget", "snapshot", "resource"])
def test_inconsistent_event_rejected(fault):
    from specsim.batch_stats import replay

    events = simulate(pair(), mode="dual", x=1, y=1)

    def first(name, stage=None):
        return next(e for e in events if e["event"] == name and (stage is None or e["stage"] == stage))

    if fault == "member":
        first("start")["members"][0] = "S"
    elif fault == "foreign":
        first("start", "V")["inputs"][0]["request_id"] = "S"
    elif fault == "charge":
        first("start")["duration_us"] += 1
    elif fault == "return":
        first("returned")["t_us"] -= 1
    elif fault == "root":
        first("verdict")["branch_id"] = "a"
    elif fault == "producer":
        first("pending")["producer"] = "other"
    elif fault == "rows":
        first("start", "V")["rows"] = 2.0
    elif fault == "sync":
        first("sync")["y_done_us"] -= 1
    elif fault == "verdict":
        first("verdict")["matched"] = []
    elif fault == "swap":
        first("swap")["target"] = "A"
    elif fault == "commit":
        first("commit")["t_us"] -= 1
    elif fault == "missing":
        events.remove(first("prepared"))
        for i, e in enumerate(events, 1):
            e["seq"] = i
    elif fault == "node":
        first("draft_read")["nodes"][0]["request_id"] = "S"
    elif fault == "position":
        first("admit")["slot"] += 1
    elif fault == "release":
        first("release", "Y")["t_us"] += 1
    elif fault == "budget":
        first("start", "V")["inputs"][0]["budget"] = 1
    elif fault == "snapshot":
        first("draft_read")["snapshot"]["prefix"] = "x"
    elif fault == "resource":
        first("start", "X")["resource"] = "verify"
    with pytest.raises(ValueError):
        replay(events)


def test_all_serializations_and_empty_queue(tmp_path):
    from specsim.batch_stats import replay
    from specsim.e004 import run

    folder = tmp_path / "formal"
    run(CONFIG, folder)
    by_case = {}
    for line in (folder / "events.jsonl").read_text().splitlines():
        e = json.loads(line)
        by_case.setdefault(e["case_id"], []).append(e)
    for _, _, events, _ in trials(json.loads(CONFIG.read_text())):
        case_id = events[0]["case_id"]
        assert replay(by_case[case_id]) == replay(events)
    with (folder / "summary.csv").open() as file:
        summary = {r["case_id"]: r for r in csv.DictReader(file)}
    assert summary["tail-dual"]["fallbacks"] == "2"
    assert summary["queue-dual"]["rows"] == "16"
    assert summary["short_target-dual"]["tokens_per_s"] == ""
    with (folder / "requests.csv").open() as file:
        requests = {(r["case_id"], r["request_id"]): r for r in csv.DictReader(file)}
    assert requests["queue-dual", "4"]["wait_us"] == "9"
    assert requests["zero-dual", "Z"]["admit_us"] == ""
    assert requests["zero-dual", "Z"]["first_commit_us"] == ""
    empty = tmp_path / "empty.json"
    data = json.loads(CONFIG.read_text())
    data["cases"] = [c for c in data["cases"] if c["id"] == "empty"]
    empty.write_text(json.dumps(data))
    run(empty, tmp_path / "empty")
    for name in ("works", "steps", "requests"):
        assert len((tmp_path / "empty" / (name + ".csv")).read_text().splitlines()) == 1
