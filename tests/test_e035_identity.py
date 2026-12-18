import pytest

from e035_probe import probe
from specsim.engine import Engine


@pytest.mark.parametrize("source", ["unknown", "initial", "draft"])
@pytest.mark.parametrize("target", ["zx", "yx", "ax"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("witness", [0, 5, 7])
def test_queued_identity(source, target, reverse, witness):
    row = probe(source, target, reverse, witness)
    if source == "unknown":
        assert row["error"] == "stale verification inputs"
        assert row["reads"] == row["charged"] == row["registrations"] == []
        return
    assert row["error"] is None
    produced = source == "draft"
    at = 7 if produced else 5
    assert row["reads"] == [at]
    assert row["prefix"] == target[0] and row["producer"] is None
    assert [at, "cancel", "V1", "z", "D" if produced else None, "draft_unavailable"] in row["trace"]
    assert [e[3] for e in row["trace"] if e[1] == "accept"] == (["a"] if target == "ax" else [])
    starts = ["V0", "W"] if witness else ["V0"]
    assert row["charged"] == (["D"] if produced else []) + starts
    assert row["registrations"][-len(starts):] == (starts[::-1] if reverse else starts)
    if witness and target != "ax":
        assert [at + witness - 5, "discard", "W", "au", None, "ancestor_rejected"] in row["trace"]


@pytest.mark.parametrize("paths", [("a", "ab"), ("a", "z"), ("z", "za")])
def test_every_declared_edge_checked_before_target(paths):
    row = probe("initial", "ax", False, paths=paths)
    assert row["error"] == "stale verification inputs"
    assert row["reads"] == row["charged"] == []


def test_queued_descendant_cannot_be_substituted(monkeypatch):
    original = Engine.update_ready

    def substitute(engine):
        if "V1" in engine.waiting:
            engine.requests["R"].pending["z"] = "replacement"
        original(engine)

    monkeypatch.setattr(Engine, "update_ready", substitute)
    row = probe("draft", "yx", False)
    assert [2, "cancel", "V1", "z", "D", "draft_unavailable"] in row["trace"]
    assert row["error"] is None and row["charged"] == ["D", "V0"]


@pytest.mark.parametrize("initial", [("",), ("a", "a"), ("ab",)])
def test_invalid_initial_pool_fails_before_charging(initial):
    from specsim.policy import Plan, Work
    from specsim.verification import GreedyVerifier

    def policy(view):
        return Work("V", "V", "q", ("R",), (), "v", round_id=1, verify_paths=initial[:1])

    plan = Plan.empty_request("R")
    plan.initial["R"] = initial
    events = []
    with pytest.raises(ValueError, match="initial"):
        Engine("invalid", plan, lambda w: 5, GreedyVerifier("a", 1), events,
               policy=policy, limit=1).run()
    assert not any(e["event"] == "start" for e in events)
