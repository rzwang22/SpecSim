"""Physical launch requires a logical predecessor, even at identical virtual time."""
import pytest

from e004_r1_probe import find, move_before, pair
from specsim.batch_stats import replay
from specsim.batches import simulate


@pytest.mark.parametrize("kind,fields", [
    ("returned", {}), ("sync", {}), ("commit", {}), ("stop", {}),
    ("recycle", {}), ("admit", {"request_id": "Q"}), ("step", {"step": 2}),
])
def test_slot_replacement_waits_for_entire_decision(kind, fields):
    events = simulate(pair(), m=1, x=1, y=1)
    _, _, requests, total = replay(events)
    assert [(r["slot"], r["admit_us"]) for r in requests] == [(0, 0), (0, 9)]
    assert total["drain_us"] == 18
    work = find(events, "create", stage="D", request_id="Q")
    move_before(events, work["work_id"], find(events, kind, **fields))
    assert find(events, "release", stage="Y")["seq"] < work["seq"]
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("mode,work,kind,filters", [
    ("single", "1.A.D", "admit", {}), ("single", "1.A.D", "step", {}),
    ("ar", "1.A.V", "admit", {}), ("ar", "1.A.V", "step", {}),
    ("single", "1.A.X", "prepared", {}), ("single", "1.A.Y", "verdict", {"request_id": "Q"}),
    ("dual", "1.A.V", "sent", {}), ("dual", "1.B.D", "sent", {}),
    ("dual", "2.B.X", "sync", {}), ("dual", "2.B.X", "swap", {}),
    ("dual", "2.B.X", "step", {"step": 2}),
    ("serial", "2.B.D", "sync", {}), ("ar", "2.B.V", "sync", {}),
])
@pytest.mark.parametrize("phases", [("create",), ("create", "ready", "start")])
def test_create_needs_business_precondition(mode, work, kind, filters, phases):
    events = simulate(pair(), mode=mode, m=2 if mode == "single" else 1, x=1, y=1)
    replay(events)
    move_before(events, work, find(events, kind, **filters), phases)
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("work", ["1.A.V", "1.B.D"])
def test_zero_latency_still_requires_logical_send(work):
    events = simulate(pair(), mode="dual")
    move_before(events, work, find(events, "sent"))
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("d,other", [(3, "V"), (4, "Y")])
def test_independent_tied_work_can_reorder(d, other):
    events = simulate(pair(), mode="dual", d=d, v=3, x=1, y=1)
    expected = replay(events)
    move_before(events, "1.B.D", find(events, "create", stage="V"))
    assert replay(events)[1:] == expected[1:]
    # Both devices release at the same tick. Callback order is independent.
    move_before(events, "1.B.D", find(events, "complete", stage=other), ("complete", "release"))
    assert replay(events)[1:] == expected[1:]


@pytest.mark.parametrize("d,kind", [(3, "verdict"), (4, "returned")])
def test_parallel_draft_may_interleave_but_must_finish_before_sync(d, kind):
    events = simulate(pair(), mode="dual", d=d, v=3, x=1, y=1)
    expected = replay(events)
    move_before(events, "1.B.D", find(events, kind), ("draft_read",))
    assert replay(events) == expected
    if d == 4:
        move_before(events, "1.B.D", find(events, "commit"), ("prepared",))
        with pytest.raises(ValueError):
            replay(events)


@pytest.mark.parametrize("x,y,shared", [(0, 0, False), (0, 1, False), (1, 0, False), (1, 1, True)])
def test_tail_and_reverse_registration(x, y, shared):
    items = pair()
    items[1].update(limit=3, private_target="qrs", drafts={"": "q", "qr": "s"})
    first, second = [], []
    opts = dict(mode="dual", x=x, y=y, shared=shared)
    events = simulate(items, registrations=first, **opts)
    rev = simulate(items, reverse=True, registrations=second, **opts)
    assert events == rev
    if not shared:
        assert first != second
    works, steps, _, total = replay(rev)
    assert [s["prepared"] for s in steps] == [False, True, False]
    assert total["fallbacks"] == 1
    assert (total["X_calls"], total["Y_calls"]) == (3*x, 3*y)
    if shared:
        assert any(w["ready_us"] < w["start_us"] for w in works if w["stage"] == "D")
    # Spoof the other producer with the same local round number.
    find(rev, "start", stage="V", step=2)["inputs"][0]["producer"] = steps[0]["producer"]
    with pytest.raises(ValueError):
        replay(rev)
