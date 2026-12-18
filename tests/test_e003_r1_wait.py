"""A bound cross-window candidate can have a cost without a verdict on it."""
import pytest

from specsim.decode import DraftTable
from specsim.engine import Engine
from specsim.parallel import micro, one_position
from specsim.policy import Plan, Stop, Work
from specsim.verification import GreedyVerifier
from specsim.windows import summarize_windows


@pytest.mark.parametrize("d,expected", [(2000, 1000), (3000, 0), (5000, 2000)])
def test_binding_precedes_target_access(d, expected):
    full, gap = [micro(target=t, old_us=d) for t in ("ab", "a")]
    v1, v2 = [e for e in full if e["event"] == "start" and e["stage"] == "V"]
    assert full[:v2["seq"]] == gap[:v2["seq"]]
    assert (v1["t_us"], v2["t_us"]) == (0, max(d, 3000))
    assert v2["bindings"] == [{"path": "ab", "producer": "r1.D"}]
    for events, output, reason, reused in [(full, "ab", "limit", 1), (gap, "a", "target_uncovered", 0)]:
        rows, total = summarize_windows(events)
        assert (total["output"], total["stop_reason"], total["reused"]) == (output, reason, reused)
        assert (total["accepted"], total["rejected"], total["corrections"]) == (1 + reused, 0, 0)
        assert (total["draft_busy_us"], total["verify_busy_us"]) == (d, 6000)
        assert total["drain_us"] == max(d, 3000) + 3000
        assert rows[1]["compared"] == ("b" if reused else "")
        assert [r["reuse_wait_us"] for r in rows] == [expected, 0]
        assert total["reuse_wait_us"] == expected


@pytest.mark.parametrize("d", [2000, 5000])
def test_no_wait_charged_without_a_consumer(d):
    def before_second_verification(view):
        action = one_position(view)
        if isinstance(action, Work) and action.stage == "V" and view.prefix:
            return Stop("client_cancel")
        return action

    plan = Plan.empty_request("R")
    plan.initial["R"] = ("a",)
    events = Engine("no-bind", plan, lambda w: d if w.stage == "D" else 3000,
                    GreedyVerifier("ab", 2, bonus=False), [], policy=before_second_verification,
                    draft_provider=DraftTable({"": "ab"}), limit=2, audit=True).run()
    rows, total = summarize_windows(events)
    assert (total["output"], total["verify_calls"], total["drafted"]) == ("a", 1, 1)
    assert total["stop_us"] == max(d, 3000)
    assert [r["reuse_wait_us"] for r in rows] == [0]
    assert total["reuse_wait_us"] == total["reused"] == 0
