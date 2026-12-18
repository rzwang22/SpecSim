"""Inspect real SimPy releases, not just the final public token string."""
import pytest

from e003_r1_cases import instrument, queue_trial, residual, stop_trial
from specsim.parallel import WindowPolicy
from specsim.stats import summarize


def select(events, name):
    return [e for e in events if e["event"] == name]


@pytest.mark.parametrize("gamma", [1, 2])
@pytest.mark.parametrize("d,v", [(3, 1), (1, 3)])
@pytest.mark.parametrize("reverse", [False, True])
def test_stop_cuts_off_pending_join_but_not_physical_work(gamma, d, v, reverse):
    engine, audit = stop_trial(gamma, d, v, reverse)
    events = engine.run()
    stop, = select(events, "stop")
    assert (stop["t_us"], stop["prefix"], stop["reason"]) == (1, "", "client_cancel")
    assert not audit["target_reads"]
    assert engine.requests["R"].prefix == stop["prefix"]
    assert not residual(engine)
    late = "r1.D1" if v < d else "r1.V"
    assert [(t, active) for t, _, active, _ in audit["observations"]] == [(0, []), (1, [late])]
    assert audit["registered"] == (["r1.D1", "r1.V"] if reverse else ["r1.V", "r1.D1"])
    assert sorted(audit["charged"]) == ["r1.D1", "r1.V"]
    assert [(e["stage"], e["t_us"]) for e in select(events, "start")] == [("V", 0), ("D", 0)]
    assert sorted((e["stage"], e["t_us"]) for e in select(events, "release")) == [("D", d), ("V", v)]
    assert audit["draft_reads"] == [[d, "", 0]]
    assert not any(e["event"] in {"staged", "compare", "verdict", "accept", "commit"} for e in events)
    assert not any(e["event"] in {"create", "pending", "start", "retain"} for e in events[stop["seq"]:])
    assert [e["work_id"] for e in select(events, "discard") if e["t_us"] == 3] == [late]
    assert [e["path"] for e in select(events, "retire")] == (["a"] if d < v else [])
    totals = summarize(events)
    assert totals["outputs"]["R"] == stop["prefix"] and totals["last_commit_us"] is None
    assert totals["pending"]["R"] == []
    assert (totals["draft_busy_us"], totals["verify_busy_us"]) == (d, v)
    assert (totals["overlap_us"], totals["drain_us"]) == (1, 3)


def test_unfinished_join_without_a_stop_remains_a_deadlock():
    first = WindowPolicy(2)
    engine, _ = instrument(lambda view: () if view.settled else first(view),
                           "ab", {"": "a", "a": "b"}, 3, 1, False)
    with pytest.raises(RuntimeError, match="deadlock or unsatisfied dependency"):
        engine.run()
    assert engine.joins and not engine.stopped


@pytest.mark.parametrize("kind", ["absent", "retired", "live"])
def test_queue_is_settled_once_before_policy_decides(kind):
    runs = []
    for reverse in (False, True):
        engine, audit = queue_trial(kind, reverse)
        events = engine.run()
        runs.append(events)
        assert not residual(engine)
        queued = [e for e in events if e["work_id"] == "D2"]
        live = kind == "live"
        target, next_id = ("bd", "D2") if live else ("zx", "fresh")
        assert audit["registered"][:2] == (["D1", "V1"] if reverse else ["V1", "D1"])
        assert audit["registered"][2:] == [next_id, "V2"]
        assert audit["charged"] == ["V1", "D1", next_id, "V2"]
        assert audit["target_reads"] == [[3, 0], [9, 1]]
        assert audit["draft_reads"] == [[3, "a", 0], [6, target[0], 0]]
        assert [(t, p, active) for t, p, active, _ in audit["observations"]] == [
            (0, "", []), (3, target[0], ["D2"] if live else []), (6, target[0], []), (9, target, [])]
        observed_through = audit["observations"][1][-1]
        if kind == "retired":
            assert [e["event"] for e in queued] == ["create", "ready", "cancel"]
            cancel = queued[-1]
            assert cancel["seq"] <= observed_through
            assert (cancel["t_us"], cancel["path"], cancel["reason"]) == (3, "b", "parent_retired")
        elif live:
            assert not select(queued, "cancel")
            assert select(queued, "start")[0]["seq"] > observed_through
        else:
            assert not queued
        assert [(e["work_id"], e["t_us"]) for e in select(events, "start")] == [
            ("V1", 0), ("D1", 0), (next_id, 3), ("V2", 6)]
        assert [(e["t_us"], e["prefix"]) for e in select(events, "commit")] == [
            (3, target[0]), (9, target)]
        assert [(e["path"], e["t_us"]) for e in select(events, "pending") if e["work_id"]] == [
            (target, 6)]
        assert [(e["t_us"], e["reason"]) for e in select(events, "stop")] == [(9, "limit")]
        totals = summarize(events)
        assert totals["outputs"]["R"] == engine.requests["R"].prefix == target
        assert (totals["draft_busy_us"], totals["verify_busy_us"], totals["overlap_us"]) == (6, 6, 3)
        assert (totals["invalid_draft_us"], totals["invalid_tail_us"], totals["drain_us"]) == (3, 0, 9)
    assert runs[0] == runs[1]


@pytest.mark.parametrize("target", ["zx", "bd"])
def test_queued_verifier_loses_removed_or_already_resolved_candidate(target):
    from specsim.policy import Stop, Work

    def decide(view):
        if not view.settled:
            return tuple(Work(f"V{i}", "V", "one", ("R",), (), "verify", round_id=1,
                              verify_paths=(path,)) for i, path in enumerate("ab"))
        return () if view.active else Stop("client_cancel")

    engine, audit = instrument(decide, target, {}, 3, 3, False, initial=("a", "b"))
    events = engine.run()
    cancel, = select(events, "cancel")
    assert (cancel["work_id"], cancel["path"], cancel["t_us"]) == ("V1", "b", 3)
    assert audit["observations"][-1] == [3, target[0], [], cancel["seq"]]
    assert audit["charged"] == ["V0"] and audit["target_reads"] == [[3, 0]]
    assert not residual(engine)


def test_unknown_verification_path_is_still_an_error():
    from specsim.policy import Work

    def malformed(view):
        return Work("V", "V", "one", ("R",), (), "verify", round_id=1, verify_paths=("x",))

    engine, audit = instrument(malformed, "ab", {}, 3, 3, False)
    with pytest.raises(ValueError, match="stale verification inputs"):
        engine.run()
    assert not audit["charged"]
