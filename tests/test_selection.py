import pytest

from specsim.e001 import run_case
from specsim.stats import summarize


@pytest.mark.parametrize("name,r_out,r_matches,r_paths,total", [
    ("C1", "abc", 2, ["a", "ab"], 5),
    ("C2", "ab", 1, ["a", "ax"], 4),
])
def test_tree(scenario, name, r_out, r_matches, r_paths, total):
    events = run_case(*scenario(name))
    row = summarize(events)
    assert row["candidate_nodes"] == 5
    assert row["selected_nodes"] == 3
    assert row["rows_by_request"] == {"R": 3, "S": 2}
    assert row["logical_rows"] == row["physical_rows"] == 5
    assert row["verify_calls"] == 1
    assert row["verify_busy_us"] == row["last_commit_us"] == row["drain_us"] == 4000
    assert row["accepted_by_request"] == {"R": r_matches, "S": 1}
    assert row["accepted"] == r_matches + 1
    assert row["output_tokens"] == total
    assert row["pending"] == {"R": [], "S": []}
    assert [(e["request_id"], e["tokens"], e["t_us"]) for e in events
            if e["event"] == "commit"] == [("R", list(r_out), 4000), ("S", list("uv"), 4000)]
    assert [(e["members"], e["t_us"]) for e in events
            if e["event"] == "start"] == [(["R", "S"], 0)]
    assert [e["selection"] for e in events if e["event"] == "select"] == [
        {"R": r_paths, "S": ["u"]}]


@pytest.mark.parametrize("paths,error", [
    (["ab"], "parent"),
    (["a", "u"], "cross-request"),
    (["a", "a"], "duplicate"),
    (["a", "az"], "unknown"),
    (["a", "ab", "ax"], "budget"),
])
def test_reject_before_allocation(scenario, paths, error):
    workload, case = scenario("C1")
    case["selection"]["R"] = paths
    events = []
    with pytest.raises(ValueError, match=error):
        run_case(workload, case, events=events)
    assert not any(e["event"] in {"start", "commit"} for e in events)


@pytest.mark.parametrize("target,out,accepted", [
    ("", "", 0), ("a", "a", 1), ("ab", "ab", 2), ("axy", "ax", 1), ("zq", "z", 0),
])
def test_recompute_and_exhaustion(scenario, target, out, accepted):
    workload, case = scenario("C1")
    before = run_case(workload, case)
    case["private_targets"]["R"] = target
    events = run_case(workload, case)
    assert [e for e in before if e["t_us"] == 0] == [e for e in events if e["t_us"] == 0]
    row = summarize(events)
    assert row["outputs"]["R"] == out
    assert row["accepted_by_request"]["R"] == accepted


def test_new_candidates_reversed_requests_and_slack(scenario):
    workload, case = scenario("C1")
    workload["requests"].reverse()
    workload["initial"]["R"] = ["k", "kj"]
    case["private_targets"]["R"] = "kjl"
    case["selection"] = {"S": [], "R": ["kj", "k"]}
    events = run_case(workload, case)
    row = summarize(events)
    assert row["outputs"] == {"S": "u", "R": "kjl"}
    assert row["rows_by_request"] == {"S": 1, "R": 3}
    assert row["physical_rows"] == 4
    assert [e["request_id"] for e in events if e["event"] == "commit"] == ["S", "R"]


def test_roots_alone(scenario):
    workload, case = scenario("C1")
    workload["budget_rows"] = 2
    case["selection"] = {"R": [], "S": []}
    row = summarize(run_case(workload, case))
    assert row["outputs"] == {"R": "a", "S": "u"}
    assert row["accepted"] == 0
    assert row["selected_nodes"] == 0
    assert row["logical_rows"] == 2


@pytest.mark.parametrize("initial", [["ab"], ["a", "a"], ["a", ""]])
def test_bad_candidate_pool(scenario, initial):
    workload, case = scenario("C1")
    workload["initial"]["R"] = initial
    with pytest.raises(ValueError):
        run_case(workload, case)


def test_budget_below_roots(scenario):
    workload, case = scenario("C1")
    workload["budget_rows"] = 1
    case["selection"] = {"R": [], "S": []}
    with pytest.raises(ValueError, match="budget"):
        run_case(workload, case)
