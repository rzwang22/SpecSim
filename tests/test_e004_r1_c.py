import json

import pytest

from e004_r1_probe import find, pair
from specsim.batch_stats import replay
from specsim.batches import simulate


def test_work_table_uses_stage_inputs_and_charges_the_batch_once():
    events = simulate(pair(), m=2, x=1, y=1)
    for e in events:
        if e["event"] == "start":
            e["annotation"] = "synthetic"
    works, steps, _, total = replay(events)
    d, x, v, y = works
    assert [(c["stage"], c["rows"]) for c in works] == [
        ("D", None), ("X", None), ("V", 4), ("Y", None)]
    for compute, transfer in ((d, x), (v, y)):
        inputs = json.loads(compute["inputs"])
        assert inputs == find(events, "start", work_id=compute["work_id"])["inputs"]
        assert [i["request_id"] for i in inputs] == ["P", "Q"]
        assert json.loads(transfer["inputs"]) == compute["work_id"]
    assert [i["rows"] for i in json.loads(v["inputs"])] == [2, 2]
    assert v["rows"] == sum(s["rows"] for s in steps) == total["rows"]
    assert [total[s + "_busy_us"] for s in "DXVY"] == [2, 1, 5, 1]
    assert total["drain_us"] == 9


@pytest.mark.parametrize("stage,field,value", [
    ("X", "inputs", ["foreign"]), ("Y", "inputs", ["foreign"]),
    ("X", "rows", 1), ("Y", "rows", 81), ("D", "rows", 2),
    ("D", "source", "other"), ("V", "source", "other")])
def test_incompatible_start_field(stage, field, value):
    events = simulate(pair(), m=2, x=1, y=1)
    start = find(events, "start", stage=stage)
    assert field not in start
    start[field] = value
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("stage,field", [("D", "inputs"), ("V", "inputs"),
                                         ("X", "source"), ("Y", "source")])
def test_missing_stage_input(stage, field):
    events = simulate(pair(), m=2, x=1, y=1)
    del find(events, "start", stage=stage)[field]
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("member", [False, True])
@pytest.mark.parametrize("value", [None, True, 1.0, 0, -1])
def test_strict_verification_rows(member, value):
    # One root row makes True and 1.0 numerically equal to the correct count.
    events = simulate(pair(), mode="ar")
    start = find(events, "start", stage="V")
    row = start["inputs"][0] if member else start
    assert row.pop("rows") == 1
    if value is not None:
        row["rows"] = value
    with pytest.raises(ValueError):
        replay(events)


def test_member_rows_cannot_be_redistributed_with_unchanged_total():
    events = simulate(pair(), m=2)
    p, q = find(events, "start", stage="V")["inputs"]
    p["rows"] -= 1
    q["rows"] += 1
    with pytest.raises(ValueError):
        replay(events)
