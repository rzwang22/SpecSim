"""E005-C. A correct but unselected sibling must never become a verified match."""

import pytest

from specsim.batch_stats import replay
from specsim.batches import simulate
from specsim.budget import Pick


def trace(selector="progress", x=1):
    # The tied children cost one row each. Only ab fits after a and u.
    requests = [
        dict(id="R", private_target="ax", limit=2, method="tree", depth=2, budget=3,
             phase_cap=1, goal=1400, drafts={"": ["a", "ab", "ax"]},
             scores={"": [["a", 900], ["ab", 400], ["ax", 400]]}),
        dict(id="S", private_target="uv", limit=2, method="tree", depth=2, budget=2,
             phase_cap=1, goal=800, drafts={"": ["u"]}, scores={"": [["u", 600]]}),
    ]
    return simulate(requests, m=2, batch_budget=5, selector=selector, x=x, y=1)


def find(events, kind, stage=None):
    return next(e for e in events if e["event"] == kind and e["stage"] == stage)


@pytest.mark.parametrize("kind,stage,keys,value", [
    ("draft_read", "D", ("nodes", 1, "score"), 399),
    ("draft_read", "D", ("nodes", 1, "parent_id"), None),
    ("draft_read", "D", ("nodes", 1, "producer"), "other"),
    ("draft_read", "D", ("nodes", 1, "request_id"), "S"),
    ("pending", "D", ("score",), 900.0),
    ("select", None, ("picks", 0, "round_id"), True),
    ("select", None, ("picks", 0, "phase"), 2),
    ("select", None, ("picks", 1, "request_id"), "R"),
    ("select", None, ("picks", 2, "producer"), "other"),
    ("select", None, ("picks", 2, "score"), 399),
    ("select", None, ("allocations", 0, "selected", 1), "unknown"),
    ("select", None, ("allocations", 0, "phase_cap"), 2),
    ("select", None, ("allocations", 0, "phase_left"), 0),
    ("select", None, ("allocations", 0, "final_left"), 0),
    ("select", None, ("rows",), 4),
    ("select", None, ("score",), 1899),
    ("select", None, ("idle",), 1),
    ("start", "X", ("payload", 0, "selected", 1), "unknown"),
    ("sent", None, ("payload", 0, "request_id"), "S"),
    ("start", "V", ("inputs", 0, "paths", 1), "ax"),
    ("start", "V", ("inputs", 0, "round_id"), 2),
    ("start", "V", ("rows",), 6),
    ("accept", "V", ("producer",), "other"),
    ("retire", "V", ("round_id",), 2),
])
def test_contradictory_record(kind, stage, keys, value):
    events = trace()
    field = find(events, kind, stage)
    for key in keys[:-1]:
        field = field[key]
    old = field[keys[-1]]
    assert old != value or type(old) is not type(value)
    field[keys[-1]] = value
    with pytest.raises(ValueError):
        replay(events)


def test_duplicate_and_phase_limit_before_audit():
    events = trace()
    decision = find(events, "select")
    decision["picks"][2] = dict(decision["picks"][0], phase=2)
    with pytest.raises(ValueError):
        replay(events)
    events = trace()
    find(events, "arrival")["phase_cap"] = 0
    find(events, "select")["allocations"][0]["phase_cap"] = 0
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("x", [0, 1])
def test_same_tick_send_cannot_precede_selection(x):
    events = trace(x=x)
    decision = find(events, "select")
    send = find(events, "create", "X") if x else find(events, "sent")
    assert send["t_us"] == decision["t_us"] and send["seq"] == decision["seq"] + 1
    i = events.index(decision)
    events[i:i + 2] = send, decision
    send["seq"], decision["seq"] = decision["seq"], send["seq"]
    with pytest.raises(ValueError):
        replay(events)


def second_sibling(view):
    r, s = view.offers
    return Pick(r.options[0], 1), Pick(s.options[0], 1), Pick(r.options[2], 2)


@pytest.mark.parametrize("name", ["round_robin", "global", "progress"])
def test_legal_equal_price_substitution_violates_named_rule(name):
    original = trace(name)
    other = trace(second_sibling if name == "progress" else
                  lambda view: [Pick(p.option, 2) for p in second_sibling(view)])
    for events, child, accepted in ((original, "ab", 2), (other, "ax", 3)):
        decision = find(events, "select")
        assert (decision["rows"], decision["score"]) == (5, 1900)
        assert [p["path"] for p in decision["picks"]] == ["a", "u", child]
        _, _, requests, total = replay(events)
        assert [r["output"] for r in requests] == ["ax", "uv"]
        assert total["accepted"] == accepted
    # All fields down to V inputs and retirement agree with this alternate
    # decision. Only the specified policy can rule out the tie break.
    find(other, "scenario")["policy"] = find(other, "select")["policy"] = name
    with pytest.raises(ValueError):
        replay(other)


def test_unselected_match_cannot_be_reported_as_accepted():
    events, alternate = trace(), trace(second_sibling)
    # Keep selection, transfers, V inputs and private reads. Replace the
    # entire result including verdict, accept, commit, retire and stop.
    split = events.index(find(events, "verdict", "V"))
    assert events[split]["reason"] == "correction"
    assert alternate[split]["reason"] == "accepted"
    assert [e for e in events if e["event"] == "target_read"] == [
        e for e in alternate if e["event"] == "target_read"]
    events[split:] = alternate[split:]
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("order", ["RS", {"R": 0, "S": 1}])
def test_order_must_be_an_array_even_if_iteration_agrees(order):
    events = trace(second_sibling)
    assert events[0]["order"] == list(order)
    events[0]["order"] = order
    with pytest.raises(ValueError):
        replay(events)


@pytest.mark.parametrize("scores", [None, [], False])
def test_score_table_must_be_a_mapping(scores):
    spec = dict(id="R", method="tree", private_target="a", limit=1,
                drafts={"": ["a"]}, scores=scores)
    events = []
    with pytest.raises(ValueError):
        simulate([spec], m=2, batch_budget=2, selector=lambda view: (), x=1, events=events)
    assert not any(e["stage"] in ("X", "V") for e in events)


def test_last_target_gap_precedes_result_transfer():
    spec = dict(id="R", private_target="a", limit=3, depth=2, method="tree",
                drafts={"": ["a", "ab"]}, scores={"": [["a", 900], ["ab", 800]]})
    events = simulate([spec], m=2, batch_budget=3, selector="global", x=1, y=1)
    assert not replay(events)[3]["covered"]
    gap = find(events, "gap", "V")
    start = find(events, "start", "Y")
    assert gap["t_us"] == start["t_us"] == 8
    events.remove(gap)
    events.insert(events.index(start) + 1, gap)
    for seq, e in enumerate(events, 1):
        e["seq"] = seq
    with pytest.raises(ValueError):
        replay(events)
