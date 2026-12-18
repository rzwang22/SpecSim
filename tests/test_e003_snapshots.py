"""Input provenance in the E001/E002 combination, before adding a policy."""
import pytest

from e003_probe import probe


@pytest.mark.parametrize("duration", (2000, 3000, 5000))
@pytest.mark.parametrize("omit_z", (False, True))
def test_old_d_reads_its_start_snapshot(duration, omit_z):
    row = probe(duration, omit_z)
    assert row["reads"] == [[duration, "", 1, "b"]]
    assert row["error"] is None
    if duration >= 3000:
        assert [duration, "discard", "D", "ab"] in row["trace"]
    else:
        assert [2000, "pending", "D", "ab"] in row["trace"]
        assert [3000, "retire", "V", "ab"] in row["trace"]


def test_batch_wait_and_unstarted_cancellation():
    from specsim.decode import DraftTable
    from specsim.engine import Engine
    from specsim.policy import Plan, Stop, Work
    from specsim.verification import TargetVerifier

    observations, charged = [], []

    def decide(view):
        observations.append(view)
        if not view.now_us:
            return (Work("D1", "D", "one", ("R",), (), "d", parent="a", round_id=1),
                    Work("D2", "D", "one", ("R",), (), "d", parent="a", round_id=1),
                    Work("V", "V", "one", ("R",), (), "v", round_id=1, verify_paths=("a",)))
        return Stop("limit")

    def latency(work):
        charged.append(work.id)
        return 3

    plan = Plan.empty_request("R")
    plan.initial["R"] = ("a",)
    events = Engine("tie", plan, latency, TargetVerifier({"R": "z"}, ("R",), single_position=True),
                    [], policy=decide, draft_provider=DraftTable({"": "ab"}), limit=1).run()
    assert set(charged) == {"D1", "V"}
    assert [e["work_id"] for e in events if e["event"] == "cancel"] == ["D2"]
    assert dict(observations[-1].settled) == {"D1": "discard", "V": "correction"}
    assert len(observations) == 2


def test_empty_wait_cannot_advance_time():
    from specsim.engine import Engine
    from specsim.policy import Plan

    with pytest.raises(RuntimeError, match="without a stop"):
        Engine("wait", Plan.empty_request("R"), None, None, [], policy=lambda view: (),
               limit=2).run()


def test_missing_restart_is_distinct_from_missing_old_input():
    from specsim.parallel import micro

    events = micro(target="zx", old_us=5000, drafts={"": "ab"})
    assert [(e["query_key"], e["offset"], e["path"]) for e in events
            if e["event"] == "result" and e["stage"] == "D"] == [("", 1, "ab"), ("z", 0, None)]
    assert (events[-1]["prefix"], events[-1]["reason"]) == ("z", "draft_uncovered")


def test_logical_stop_freezes_prefix_even_with_active_forward():
    from specsim.parallel import micro

    events = micro(target="zx", old_us=2000, drafts={})
    stop, = (e for e in events if e["event"] == "stop")
    assert (stop["prefix"], stop["t_us"], stop["reason"]) == ("", 2000, "draft_uncovered")
    assert not any(e["event"] in ("commit", "verdict") for e in events)
    assert events[-1]["event"] == "discard" and events[-1]["t_us"] == 3000


def test_verification_binds_identity_not_only_path(monkeypatch):
    from specsim.engine import Engine
    from specsim.parallel import micro

    original = Engine.execute

    def substitute(engine, key, duration):
        yield from original(engine, key, duration)
        # Inject a same-path producer swap after start but before verification.
        if engine.jobs[key].stage == "V":
            engine.requests["R"].pending["a"] = "other"

    monkeypatch.setattr(Engine, "execute", substitute)
    with pytest.raises(ValueError, match="producer"):
        micro(target="␃", old_us=5000)
