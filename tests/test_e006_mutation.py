"""E006 D. Contradictory evidence must fail before any ledger is exported."""
import json

import pytest

from e006_probe import b1
from specsim.batch_stats import replay
from specsim.batches import simulate
from specsim.engine import Engine


def trace(*, budget=6, rate=None, requests=None, case="opaque", link=0):
    events = simulate(requests or b1()["requests"], m=2, x=link, y=link, case_id=case,
                      v=rate or {"kind": "bucket"}, batch_budget=budget, selector="global")
    replay(events)
    # Separate all field instances as in an archived stream.
    return json.loads(json.dumps(events))


def event(events, kind, **attrs):
    return next(e for e in events if e["event"] == kind and attrs.items() <= e.items())


def renumber(events):
    for i, e in enumerate(events, 1):
        e["seq"] = i


@pytest.mark.parametrize("field,value", [
    ("n", 3), ("member_rows", [2, 4]), ("member_rows", [4, 2.0]),
    ("L", 8), ("P", 8.0), ("H", 0), ("method", "exact"), ("bucket", 4),
    ("fallback", 0), ("base_us", True), ("rows_us", 12), ("penalty_us", 3),
    ("duration_us", 16), ("tariff", {"kind": "fixed", "us": 17}),
])
def test_shape_and_charge_forgery(field, value):
    events = trace()
    shape = event(events, "start", stage="V")["execution"]
    assert json.dumps(shape[field]) != json.dumps(value)
    shape[field] = value
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("budget,buckets,method,charged", [
    (4, [1, 2, 8], "bucket", 17),  # L=4 fits a smaller declared bucket.
    (6, [1, 2, 4], "exact", 16),   # L=6 fits the declared 8. Fallback is false.
])
def test_coherent_clock_wrong_shape_for_declared_tariff(budget, buckets, method, charged):
    events = trace(budget=budget, rate={"kind": "bucket", "buckets": buckets})
    v = event(events, "start", stage="V")
    assert v["execution"]["method"] == method and v["duration_us"] == charged
    # Preserve the complete work history and its internally consistent fees,
    # changing only the declared bucket list at every copy of the rate.
    events[0]["costs"]["V"]["buckets"] = [1, 2, 4, 8]
    for e in events:
        if "execution" in e:
            e["execution"]["tariff"]["buckets"] = [1, 2, 4, 8]
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("swap", ["both", "idle", "padding"])
def test_idle_is_not_padding(swap):
    specs = b1()["requests"]
    specs[0]["budget"], specs[1]["budget"] = 3, 2
    events = trace(budget=7, requests=specs)
    choice = event(events, "select")
    shape = event(events, "start", stage="V")["execution"]
    assert (choice["idle"], shape["L"], shape["P"], shape["H"]) == (2, 5, 8, 3)
    if swap != "idle":
        shape["H"] = 2
    if swap != "padding":
        choice["idle"] = 3
    with pytest.raises(ValueError):
        replay(events)


def test_swapping_member_charges_with_same_physical_shape():
    events = trace()
    v = event(events, "start", stage="V")
    assert [i["rows"] for i in v["inputs"]] == [4, 2]
    v["inputs"][0]["rows"], v["inputs"][1]["rows"] = 2, 4
    v["execution"]["member_rows"] = [2, 4]
    with pytest.raises(ValueError):
        replay(events)


def test_padding_cannot_buy_an_extra_private_read():
    events = trace()
    v = event(events, "start", stage="V")
    assert v["execution"]["H"] == 2
    verdict = event(events, "verdict", request_id="S")
    i = events.index(verdict)
    read = events[i-1]
    assert read["event"] == "target_read" and read["offset"] == 1
    events.insert(i, dict(read, offset=2, token="w"))
    renumber(events)
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("fault", ["duration", "early", "fee_split", "double", "d_shape"])
def test_single_physical_charge_and_release(fault):
    events = trace()
    v = event(events, "start", stage="V")
    if fault == "duration":
        v["duration_us"] += 1
    elif fault == "early":
        for kind in ("complete", "release"):
            event(events, kind, stage="V")["t_us"] -= 1
    elif fault == "fee_split":
        v["execution"].update(base_us=3, rows_us=14)  # Total unchanged.
    elif fault == "double":
        release = event(events, "release", stage="V")
        events.insert(events.index(release), release.copy())
        renumber(events)
    else:
        event(events, "start", stage="D")["execution"] = v["execution"]
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("link,kind,stage,anchor", [
    (1, "create", "X", "select"), (0, "create", "V", "sent"),
    (1, "target_read", "V", "release"), (1, "create", "Y", "verdict"),
    (0, "create", "D", "sync"),
])
def test_same_tick_causality_after_renumbering(link, kind, stage, anchor):
    events = trace(link=link)
    moved = event(events, kind, stage=stage, step=2 if stage == "D" else 1)
    before = event(events, anchor, step=1, **({"stage": "V"} if anchor == "release" else {}))
    assert moved["t_us"] == before["t_us"] and moved["seq"] > before["seq"]
    events.remove(moved)
    events.insert(events.index(before), moved)
    renumber(events)
    with pytest.raises(ValueError):
        replay(events)


def test_ar_reuses_slot_only_after_visible_admission():
    requests = [dict(id=r, limit=len(t), private_target=t) for r, t in
                (("P", "p"), ("Q", "qr"), ("S", "s"))]
    events = simulate(requests, m=2, mode="ar_single", v={"kind": "bucket"})
    assert replay(events)[3]["drain_us"] == 10
    admission = event(events, "admit", request_id="S")
    create = event(events, "create", stage="V", step=2)
    assert admission["t_us"] == create["t_us"] == 5 and create["members"] == ["S", "Q"]
    events.remove(create)
    events.insert(events.index(admission), create)
    renumber(events)
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("invalid", [None, False, "", "  "], ids=["null", "bool", "empty", "spaces"])
def test_even_consistent_charge_needs_a_named_resource(invalid):
    events = trace()
    events[0]["resources"]["V"] = invalid
    for e in events:
        if e["stage"] == "V":
            e["resource"] = invalid
    with pytest.raises(ValueError):
        replay(events)


def test_zero_cost_link_still_has_an_explicit_resource():
    events = trace()
    del events[0]["resources"]["X"]
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("corrupt", [False, True])
def test_event_only_rebuild_checks_all_trials_before_export(monkeypatch, tmp_path, corrupt):
    first, last = trace(), trace(case="other")
    if corrupt:
        event(last, "start", stage="V")["execution"]["P"] = 6
    path, out = tmp_path / "events.jsonl", tmp_path / "rebuilt"
    path.write_text("".join(json.dumps(e) + "\n" for e in first + last))
    monkeypatch.setattr(Engine, "run", lambda *_: pytest.fail("audit ran a simulation"))
    from specsim.e006 import rebuild
    if corrupt:
        with pytest.raises(ValueError):
            rebuild(path, out)
        assert not out.exists() or not any(out.iterdir())
    else:
        rebuild(path, out)
        assert {p.stem for p in out.glob("*.csv")} == {
            "works", "requests", "steps", "summary", "candidates", "allocations"}
