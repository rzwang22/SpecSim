"""A consumer needs a live output. An ordering edge needs only termination."""

import pytest

from r1_cases import extension
from specsim.e001 import run_case
from specsim.engine import Engine
from specsim.policy import build_plan
from specsim.stats import summarize
from specsim.verification import TargetVerifier


def times(events, work, event):
    return [e["t_us"] for e in events if e["work_id"] == work and e["event"] == event]


def cancellations(events):
    return {e["work_id"]: e for e in events if e["event"] == "cancel"}


@pytest.mark.parametrize("kind", ["D", "V", "bound"])
@pytest.mark.parametrize("duration,drain,tail", [
    (2000, 3000, 0), (3000, 3000, 0), (5000, 5000, 2000),
])
def test_rejected_output(kind, duration, drain, tail):
    workload, case = extension("D" if kind == "D" else "V", "zxy", duration)
    if kind == "bound":
        workload["jobs"][-1]["consumes"] = {"R": "D"}
    events = run_case(workload, case)
    row = summarize(events)
    assert row["outputs"] == {"R": "z"}
    assert row["pending"] == {"R": []}
    assert row["drain_us"] == drain
    assert row["last_commit_us"] == row["verify_busy_us"] == 3000
    assert row["draft_busy_us"] == row["invalid_draft_us"] == duration
    assert row["invalid_tail_us"] == tail
    assert row["verify_calls"] == 1
    assert times(events, "D", "release") == [duration]
    assert times(events, "D", "invalidate_work") == [3000]
    if duration == 2000:
        assert times(events, "D", "pending") == [2000]
        assert any(e["event"] == "retire" and e["path"] == "ab" for e in events)
    else:
        assert times(events, "D", "discard") == [duration]
    assert times(events, "later", "cancel") == [drain]
    assert not times(events, "later", "start")
    assert not times(events, "later", "commit")
    canceled = cancellations(events)["later"]
    assert canceled["reason"] and canceled["producer"] == "D" and canceled["path"] == "ab"


@pytest.mark.parametrize("kind", ["D", "V", "bound"])
@pytest.mark.parametrize("duration,ready,d_end,v_end", [
    (2000, 3000, 5000, 6000), (3000, 3000, 6000, 6000), (5000, 5000, 10000, 8000),
])
def test_accepted_output(kind, duration, ready, d_end, v_end):
    workload, case = extension("D" if kind == "D" else "V", "abc", duration)
    if kind == "bound":
        workload["jobs"][-1]["consumes"] = {"R": "D"}
    events = run_case(workload, case)
    row = summarize(events)
    assert not cancellations(events)
    assert row["invalid_draft_us"] == row["invalid_tail_us"] == 0
    assert times(events, "later", "start") == [ready]
    if kind == "D":
        assert row["outputs"] == {"R": "a"} and row["pending"] == {"R": ["b", "bc"]}
        assert row["drain_us"] == d_end
        assert row["draft_busy_us"] == 2 * duration
    else:
        assert row["outputs"] == {"R": "ab"} and row["pending"] == {"R": []}
        assert row["drain_us"] == v_end and row["verify_calls"] == 2
        assert [(e["t_us"], e["tokens"]) for e in events if e["event"] == "commit"] == [
            (3000, ["a"]), (v_end, ["b"])]


@pytest.mark.parametrize("duration,start,drain", [(2000, 3000, 6000), (3000, 3000, 6000),
                                                  (5000, 5000, 8000)])
def test_order_only_fence(duration, start, drain):
    events = run_case(*extension("fence", "zxy", duration))
    row = summarize(events)
    assert not cancellations(events)
    assert times(events, "fence", "start") == [start]
    assert times(events, "fence", "commit") == [drain]
    assert row["drain_us"] == drain
    assert row["outputs"] == {"R": "z", "S": "s"}


def test_transitive_consumers_and_ordering_after_cancel():
    workload, case = extension("fence", "zxy", 5000)
    workload["jobs"][-1]["deps"] = ["check"]
    workload["jobs"].extend([
        dict(id="child", batch="c", stage="D", members=["R"], parent="ab", token="c",
             deps=["D", "V"]),
        dict(id="deep", batch="d", stage="D", members=["R"], parent="abc", token="d",
             deps=["child"]),
        dict(id="check", batch="e", stage="V", members=["R"], consumes={"R": "deep"},
             deps=["deep"]),
    ])
    plan = build_plan(workload, case["resources"])
    charges = []

    def latency(work):
        charges.append(work.id)
        return case["duration_us"][work.stage]

    verifier = TargetVerifier(case["private_targets"], plan.requests, single_position=True)
    events = Engine("renamed", plan, latency, verifier, []).run()
    assert charges == ["V", "D", "fence"]
    assert [(e["work_id"], e["producer"], e["t_us"]) for e in events
            if e["event"] == "cancel"] == [
        ("child", "D", 5000), ("deep", "child", 5000), ("check", "deep", 5000)]
    assert times(events, "fence", "commit") == [8000]
    assert summarize(events)["outputs"] == {"R": "z", "S": "s"}


@pytest.mark.parametrize("stage", ["D", "V"])
def test_same_tick_reversed_registration(stage):
    workload, case = extension(stage, "zxy", 3000)
    case["registration"] = ["D", "V", "later"]
    forward = run_case(workload, case)
    case["registration"].reverse()
    reverse = run_case(workload, case)
    assert forward == reverse
    assert times(forward, "later", "cancel") == [3000]
    assert times(forward, "D", "discard") == [3000]


def test_binding_cannot_substitute_another_live_candidate():
    workload, case = extension("V", "zxy", 2000)
    workload["jobs"].append(dict(id="fresh", batch="new", stage="D", parent="z",
                                 token="x", deps=["V"]))
    later = workload["jobs"][2]
    later["deps"].append("fresh")
    later["consumes"] = {"R": "D"}
    events = run_case(workload, case)
    assert cancellations(events)["later"]["path"] == "ab"
    assert summarize(events)["outputs"] == {"R": "z"}
    assert summarize(events)["pending"] == {"R": ["x"]}
    later["consumes"] = {"R": "fresh"}
    assert summarize(run_case(workload, case))["outputs"] == {"R": "zx"}
    later["consumes"] = {}
    assert summarize(run_case(workload, case))["outputs"] == {"R": "zx"}
    del later["consumes"]
    with pytest.raises(ValueError, match="ambiguous"):
        run_case(workload, case)


def test_recheck_after_queuing_and_consumption():
    workload, case = extension("V", "abc", 2000)
    workload["jobs"].append(dict(id="queued", batch="last", stage="V",
                                 deps=["D", "V"], consumes={"R": "D"}))
    events = run_case(workload, case)
    assert times(events, "queued", "ready") == [3000]
    assert times(events, "queued", "cancel") == [6000]
    assert not times(events, "queued", "start")
    assert summarize(events)["outputs"] == {"R": "ab"}


@pytest.mark.parametrize("binding", [{"R": "missing"}, {"R": "V"}, {"S": "D"},
                                     {"R": []}, None])
def test_bad_binding(binding):
    workload, case = extension("V", "abc", 2000)
    workload["jobs"][-1]["consumes"] = binding
    events = []
    with pytest.raises(ValueError, match="consumes"):
        run_case(workload, case, events)
    assert events == []


def test_binding_requires_same_request_direct_producer():
    workload, case = extension("fence", "zxy", 2000)
    workload["jobs"][-1]["consumes"] = {"S": "D"}
    with pytest.raises(ValueError, match="consumes"):
        run_case(workload, case)
    workload, case = extension("V", "abc", 2000)
    workload["jobs"][-1].update(consumes={"R": "D"}, deps=["V"])
    with pytest.raises(ValueError, match="consumes"):
        run_case(workload, case)


def test_missing_or_wrong_input_is_not_a_cancellation():
    workload, case = extension("V", "zxy", 5000)
    workload["jobs"][-1]["consumes"] = {}
    with pytest.raises(ValueError, match="one candidate"):
        run_case(workload, case)
    workload, case = extension("D", "zxy", 5000)
    workload["jobs"][-1]["parent"] = "abx"
    with pytest.raises(ValueError, match="parent"):
        run_case(workload, case)
    workload, case = extension("V", "abc", 2000)
    workload["jobs"] = [workload["jobs"][0], workload["jobs"][-1]]
    workload["jobs"][-1].update(consumes={"R": "D"}, deps=["D"])
    with pytest.raises(ValueError, match="next position"):
        run_case(workload, case)
