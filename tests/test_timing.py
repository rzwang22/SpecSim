import pytest

from specsim.e001 import run_case
from specsim.stats import summarize


@pytest.mark.parametrize("name,da,db,va,vb,overlap,shared", [
    ("A1", (0, 2000), (2000, 4000), (2000, 7000), (7000, 12000), 2000, False),
    ("A2", (0, 2000), (7000, 9000), (2000, 7000), (9000, 14000), 0, True),
    ("A3-independent", (0, 6000), (6000, 12000), (6000, 8000), (12000, 14000), 2000, False),
    ("A3-shared", (0, 6000), (8000, 14000), (6000, 8000), (14000, 16000), 0, True),
])
def test_hand_intervals(scenario, name, da, db, va, vb, overlap, shared):
    events = run_case(*scenario(name))
    ready = {"DA": 0, "DB": da[1], "VA": da[1], "VB": max(db[1], va[1])}
    for work, (start, end) in zip(["DA", "DB", "VA", "VB"], [da, db, va, vb]):
        entries = [e for e in events if e["work_id"] == work]
        assert [(e["event"], e["t_us"]) for e in entries
                if e["event"] in {"ready", "start", "complete", "release"}] == [
            ("ready", ready[work]), ("start", start), ("complete", end), ("release", end)]
        resource = "device" if shared else {"D": "draft", "V": "verify"}[work[0]]
        assert {e["resource"] for e in entries} == {resource}
    assert [(e["request_id"], e["tokens"], e["t_us"]) for e in events
            if e["event"] == "commit"] == [("A", ["p"], va[1]), ("B", ["q"], vb[1])]
    row = summarize(events)
    assert row["drain_us"] == row["last_commit_us"] == vb[1]
    assert row["draft_busy_us"] == 2 * da[1]
    assert row["verify_busy_us"] == 2 * (va[1] - va[0])
    assert row["overlap_us"] == overlap
    assert (row["verify_calls"], row["accepted"], row["output_tokens"]) == (2, 0, 2)
    assert row["invalid_draft_us"] == 0
    assert row["logical_rows"] is None


@pytest.mark.parametrize("name,token,drain,invalid,tail,pending", [
    ("B1", "a", 5000, 0, 0, ["b"]),
    ("B2", "z", 5000, 5000, 2000, []),
    ("B3-forward", "z", 3000, 3000, 0, []),
    ("B3-reverse", "z", 3000, 3000, 0, []),
])
def test_branch_lifetime(scenario, name, token, drain, invalid, tail, pending):
    events = run_case(*scenario(name))
    row = summarize(events)
    assert row["outputs"] == {"R": token}
    assert row["pending"] == {"R": pending}
    assert row["last_commit_us"] == row["verify_busy_us"] == 3000
    assert row["draft_busy_us"] == row["drain_us"] == drain
    assert row["invalid_draft_us"] == invalid
    assert row["invalid_tail_us"] == tail
    assert row["accepted"] == int(token == "a")
    assert [(e["t_us"], e["tokens"]) for e in events
            if e["event"] == "commit"] == [(3000, [token])]
    draft = [e for e in events if e["work_id"] == "D"]
    assert [(e["event"], e["t_us"]) for e in draft] == [
        ("ready", 0), ("start", 0),
        *([("invalidate_work", 3000)] if invalid and drain > 3000 else []),
        ("complete", drain), ("release", drain),
        *([("invalidate_work", 3000)] if invalid and drain == 3000 else []),
        ("discard" if invalid else "pending", drain)]
    assert all(e["branch_id"] == "a" for e in draft)
    assert draft[-1]["path"] == "ab"
    assert draft[-1]["reason"]


def test_registration_invariant(scenario, monkeypatch):
    import simpy

    registered = []
    original = simpy.Environment.process

    def observe(env, generator):
        # Count real process registrations, compare completion notifications below.
        proc = original(env, generator)
        proc.callbacks.append(lambda p: registered.append(p.value))
        return proc

    monkeypatch.setattr(simpy.Environment, "process", observe)
    traces = [[{k: v for k, v in e.items() if k != "case_id"}
               for e in run_case(*scenario(name))] for name in ("B3-forward", "B3-reverse")]
    assert registered == ["D", "V", "V", "D"]
    assert traces[0] == traces[1]
    ordered = [e["event"] for e in traces[0] if e["t_us"] == 3000]
    assert max(i for i, event in enumerate(ordered) if event == "release") < ordered.index("commit")
    assert ordered.index("commit") < ordered.index("discard")


@pytest.mark.parametrize("name,expected,waste", [("B1", ["b"], 0), ("B2", [], 1000)])
def test_published_child_before_verdict(scenario, name, expected, waste):
    workload, case = scenario(name)
    case["duration_us"]["D"] = 1000
    events = run_case(workload, case)
    assert any(e["event"] == "pending" and e["path"] == "ab" and e["t_us"] == 1000
               for e in events)
    row = summarize(events)
    assert row["pending"] == {"R": expected}
    assert row["invalid_draft_us"] == waste
    assert row["invalid_tail_us"] == 0


def test_no_lookahead(scenario):
    def visible(name):
        return [{k: v for k, v in e.items() if k != "case_id"}
                for e in run_case(*scenario(name)) if e["t_us"] < 3000]

    assert visible("B1") == visible("B2")


@pytest.mark.parametrize("deps", [["absent"], ["VB"], ["DB"], ["DA", "DA"]])
def test_bad_dependencies(scenario, deps):
    workload, case = scenario("A1")
    workload["jobs"][1]["deps"] = deps
    with pytest.raises(ValueError, match="depend|cycle"):
        run_case(workload, case)


@pytest.mark.parametrize("duration", [0, -1, 0.2, True])
def test_positive_integer_latency(scenario, duration):
    workload, case = scenario("A1")
    case["duration_us"]["D"] = duration
    with pytest.raises(ValueError):
        run_case(workload, case)
