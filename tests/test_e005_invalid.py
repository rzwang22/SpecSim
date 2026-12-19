"""Negative selection cases. A completed physical call remains chargeable."""
from dataclasses import replace

import pytest

from specsim.batches import simulate


def members():
    return [dict(id=rid, private_target="ab", limit=2, method="tree", depth=2,
                 budget=3, phase_cap=1, goal=900, drafts={"": ["a", "ab", "ax"]},
                 scores={"": [["a", score], ["ab", 600], ["ax", 0]]})
            for rid, score in (("R", 800), ("S", 700))]


@pytest.mark.parametrize("budget,option", [
    (1, {}), (True, {}), (2.0, {}), (-1, {}), (4, {"budget": 0}),
    (4, {"phase_cap": True}), (4, {"goal": -1}),
])
def test_infeasible_or_invalid_public_limits_before_dispatch(budget, option):
    specs, events = members(), []
    specs[0].update(option)
    with pytest.raises(ValueError):
        simulate(specs, m=2, batch_budget=budget, selector=lambda view: (), events=events)
    assert not any(e["event"] == "create" for e in events)


def rejected_after_d(specs, selector, budget=5):
    events = []
    with pytest.raises(ValueError):
        simulate(specs, m=2, batch_budget=budget, selector=selector, x=1, y=1, events=events)
    assert [(e["stage"], e["t_us"]) for e in events if e["event"] == "release"] == [("D", 2)]
    assert not any(e["event"] in ("select", "sent", "target_read") or e["stage"] in ("X", "V")
                   for e in events)


@pytest.mark.parametrize("fault", [
    "missing", "duplicate", "unknown", "orphan", "child_mass", "root_mass", -1, 1001, 800.0, True,
])
def test_bad_tree_or_scores_never_reach_selector(fault):
    specs = members()
    paths, scores = specs[0]["drafts"][""], specs[0]["scores"][""]
    if fault == "missing":
        scores.pop()
    elif fault == "duplicate":
        scores.append(scores[0])
    elif fault == "unknown":
        scores.append(["z", 1])
    elif fault == "orphan":
        paths.remove("a")
        scores.pop(0)
    elif fault == "child_mass":
        scores[-1][1] = 201
    elif fault == "root_mass":
        paths.append("z")
        scores.append(["z", 201])
    else:
        scores[0][1] = fault
    rejected_after_d(specs, lambda view: pytest.fail("unvalidated candidate set"))


@pytest.mark.parametrize("fault", [
    "duplicate", "orphan", "late_parent", "zero", "batch", "request", "phase_cap",
    "phase_order", "phase_type", "score", "request_id", "producer", "round_id", "node_id", "path",
])
def test_invalid_decision_fails_before_send(fault):
    from specsim.budget import Pick

    specs = members()
    if fault == "request":
        specs[0]["budget"] = 2

    def choose(view):
        a, ab, ax = view.offers[0].options
        other = view.offers[1].options[0]
        invalid = {
            "duplicate": (a, a), "orphan": (ab,), "late_parent": (ab, a), "zero": (a, ax),
            "batch": (a, other), "request": (a, ab), "score": (replace(a, score=799),),
        }
        if fault in invalid:
            return [Pick(option, 2) for option in invalid[fault]]
        if fault in ("phase_cap", "phase_order", "phase_type"):
            first = {"phase_cap": 1, "phase_order": 2, "phase_type": True}[fault]
            return [Pick(a, first), Pick(ab, 1 if fault != "phase_type" else 2)]
        # R and S share the local ID and path, but their scores differ.
        foreign = {"request_id": "S", "producer": "older", "round_id": 2,
                   "node_id": "unknown", "path": "z"}
        return [Pick(replace(a, node=replace(a.node, **{fault: foreign[fault]})), 2)]

    rejected_after_d(specs, choose, budget=3 if fault == "batch" else 5)


def test_actual_stale_node_at_same_absolute_path():
    from specsim.budget import Pick

    specs, events, history = members(), [], []
    for spec in specs:
        spec["drafts"]["a"] = ["ab"]
        spec["scores"]["a"] = [["ab", 600]]

    def reuse(view):
        option = next(o for o in view.offers[0].options if o.node.path == "ab")
        history.append(option)
        return () if len(history) == 1 else (Pick(history[0], 2),)

    with pytest.raises(ValueError):
        simulate(specs, m=2, batch_budget=4, selector=reuse, x=1, y=1, events=events)
    assert [o.node.round_id for o in history] == [1, 2]
    assert [(e["stage"], e["t_us"]) for e in events if e["event"] == "release"] == [
        ("D", 2), ("X", 3), ("V", 8), ("Y", 9), ("D", 11)]
    assert not any(e["step"] == 2 and e["stage"] in ("X", "V") for e in events)


@pytest.mark.parametrize("field", ["producer", "score", "cap"])
def test_mutating_offered_snapshot_cannot_change_bound_decision(field):
    from specsim.budget import Pick

    def choose(view):
        offer = view.offers[0]
        item = offer.options[0]
        if field == "producer":
            vars(item.node)["producer"] = "foreign"
        elif field == "score":
            object.__setattr__(item, "score", 701)
        yield Pick(item, 2)
        if field == "cap":
            object.__setattr__(offer, "cap", 9)

    rejected_after_d(members(), choose)
