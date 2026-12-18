import pytest

from e004_probe import trials
from specsim.e035 import simulate
from specsim.pool_stats import replay
from specsim.proposals import DraftResult, paths_result, run_pool


@pytest.mark.parametrize("kind,field,old,new,events", list(trials()))
def test_corrupt_serial_trace(kind, field, old, new, events):
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("target,selection,path,reason", [
    ("ab", ["x"], "a", "resolved"),  # correction equals the unselected a
    ("ab", ["x"], "x", "prefix_conflict"),
    ("ab", ["x"], "ab", "round_closed"),
    ("", ["a"], "a", "round_closed"),
    ("a", ["a"], "ab", "round_closed"),
    ("a", ["a"], "x", "prefix_conflict"),
])
def test_retire_reason_from_confirmed_prefix(target, selection, path, reason):
    events = simulate(method="tree", target=target, limit=2,
                      table={"": ["a", "ab", "x"], "a": ["ab"]}, selection={"": selection})
    row = next(e for e in events if e["event"] == "retire" and e["path"] == path)
    assert row["reason"] == reason
    first = replay(events)[2][0]
    if selection == ["x"]:
        assert first["accepted"] == 0 and first["reason"] == "correction"
    row["reason"] = "request_stopped"
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("status", ["draft_uncovered", "miss"])
def test_later_d_gap_or_miss(status):
    def draft(s):
        return DraftResult(status) if s.nodes else paths_result(s, ["a"], more=True)

    events = run_pool(drafter=draft, target="␃", limit=2)
    total = replay(events)[-1]
    retire, = [e for e in events if e["event"] == "retire"]
    if status == "miss":
        assert total["ar_tokens"] == 1 and total["output"] == "␃"
        assert retire["reason"] == "prefix_conflict"
    else:
        assert total["verify_calls"] == 0 and retire["reason"] == "request_stopped"
    retire["reason"] = "round_closed"
    with pytest.raises(ValueError):
        replay(events)


def test_physical_d_root_does_not_move_with_each_node():
    events = simulate(method="block", target="abc", table={"": "abc"}, limit=3)
    replay(events)
    last = next(e for e in events if e["event"] == "pending" and e["path"] == "abc")
    assert last["branch_id"] == "" and last["parent_id"] == "r1.D1/ab"
    last["branch_id"] = "ab"
    with pytest.raises(ValueError):
        replay(events)
