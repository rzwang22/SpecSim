import pytest

from e005_probe import find, mutations, pair
from specsim.batch_stats import replay
from specsim.batches import simulate


@pytest.mark.parametrize("events", [pytest.param(log, id=name + "-" + kind)
                                   for name, kind, _, log in mutations()])
def test_no_forged_owner_or_noninteger_work_step(events):
    with pytest.raises(ValueError):
        replay(events)


def test_actual_step_membership_and_transfers():
    events = simulate(pair(), mode="dual", x=1, y=1)
    works, steps, _, total = replay(events)
    assert [s["sync_us"] for s in steps] == [9, 16] and total["drain_us"] == 16
    assert [w["step"] for w in works] == [1]*5 + [2]*3
    assert all(type(w["step"]) is int for w in works)
    for kind in ("admit", "recycle"):
        assert [e["members"] for e in events if e["event"] == kind] == [["P"], ["Q"]]
    for kind in ("sent", "returned"):
        message = find(events, kind)
        assert message["recipients"] == ["P"]
        message["recipients"] = ["Q"]
        with pytest.raises(ValueError):
            replay(events)
        message["recipients"] = ["P"]
