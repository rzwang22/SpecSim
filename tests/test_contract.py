import csv
import hashlib
import json
from itertools import groupby
from pathlib import Path

import pytest
import simpy

from specsim.e001 import run, run_case
from specsim.engine import Engine
from specsim.policy import build_plan
from specsim.stats import summarize
from specsim.verification import Verdict

CONFIG = Path("experiments/E001/cases.json")


def test_export_round_trip(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    run(CONFIG, first)
    run(CONFIG, second)
    with pytest.raises(FileExistsError):
        run(CONFIG, first)
    manifest = json.loads((first / "manifest.json").read_text())
    assert manifest["source"] == "synthetic"
    assert manifest["input_sha256"] == hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    for name in ("events.jsonl", "summary.csv"):
        raw = (first / name).read_bytes()
        assert (second / name).read_bytes() == raw
        assert manifest["sha256"][name] == hashlib.sha256(raw).hexdigest()

    records = [json.loads(line) for line in (first / "events.jsonl").read_text().splitlines()]
    required = {"case_id", "seq", "t_us", "event", "work_id", "request_id",
                "batch_id", "resource", "deps", "branch_id", "members", "stage"}
    assert all(required <= e.keys() and type(e["t_us"]) is int for e in records)
    groups = groupby(records, key=lambda e: e["case_id"])
    rebuilt = {key: summarize(group) for key, group in groups}
    with (first / "summary.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(rebuilt) == 10
    for row in rows:
        decoded = {k: v if k == "case_id" else json.loads(v) if v else None
                   for k, v in row.items()}
        assert decoded == rebuilt[row["case_id"]]


def test_one_clock_and_completion_only_verification(scenario, monkeypatch):
    workload, case = scenario("C1")
    plan = build_plan(workload, case["resources"], case["selection"])
    clocks, charges, checks = [], [], []
    original = simpy.Environment

    def new_clock():
        env = original()
        clocks.append(env)
        return env

    def cost(work):
        charges.append((work.id, clocks[0].now))
        return 73

    def verify(rid, prefix, paths):
        checks.append((rid, clocks[0].now, prefix, paths))
        return Verdict((), "k", "correction")

    monkeypatch.setattr(simpy, "Environment", new_clock)
    events = Engine("unseen", plan, cost, verify, []).run()
    assert len(clocks) == 1
    assert charges == [("V", 0)]
    assert checks == [("R", 73, "", ("a", "ab")), ("S", 73, "", ("u",))]
    assert summarize(events)["outputs"] == {"R": "k", "S": "k"}


def test_renamed_configuration_with_new_costs(scenario):
    workload, case = scenario("A1")
    case["case_id"] = "unseen"
    case["duration_us"] = {"D": 17, "V": 11}
    case["private_targets"] = {"A": "x", "B": "w"}
    workload["jobs"].reverse()
    row = summarize(run_case(workload, case))
    assert row["drain_us"] == 45
    assert row["overlap_us"] == 11
    assert row["outputs"] == {"A": "x", "B": "w"}
    assert row["accepted_by_request"] == {"A": 1, "B": 0}


def test_same_time_acceptance_keeps_child(scenario):
    workload, case = scenario("B3-forward")
    case["private_targets"]["R"] = "a"
    row = summarize(run_case(workload, case))
    assert row["outputs"] == {"R": "a"}
    assert row["pending"] == {"R": ["b"]}
    assert row["invalid_draft_us"] == row["invalid_tail_us"] == 0


def test_queued_draft_loses_parent_without_device_cost(scenario):
    workload, case = scenario("B2")
    case["resources"]["D"] = case["resources"]["V"]
    events = run_case(workload, case)
    assert [(e["event"], e["t_us"]) for e in events if e["work_id"] == "D"] == [
        ("ready", 0), ("cancel", 3000)]
    row = summarize(events)
    assert row["drain_us"] == 3000
    assert row["outputs"] == {"R": "z"}
    assert row["draft_busy_us"] == row["invalid_draft_us"] == 0


def test_canceled_input_never_unblocks_dependent_verification(scenario):
    workload, case = scenario("B2")
    case["resources"]["D"] = case["resources"]["V"]
    workload["jobs"].append({"id": "later", "batch": "next", "stage": "V", "deps": ["D"]})
    events = run_case(workload, case)
    assert [(e["work_id"], e["reason"]) for e in events if e["event"] == "cancel"] == [
        ("D", "parent_retired"), ("later", "dependency_canceled")]
    assert summarize(events)["verify_calls"] == 1


def test_missing_draft_parent_is_an_input_error(scenario):
    workload, case = scenario("B2")
    workload["jobs"][0]["parent"] = "absent"
    with pytest.raises(ValueError, match="parent"):
        run_case(workload, case)
