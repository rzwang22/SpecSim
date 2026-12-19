from dataclasses import FrozenInstanceError, fields

import pytest

from e004_r1_probe import find
from specsim.batch_stats import replay
from specsim.batches import simulate
from specsim.engine import Engine


def members():
    return [dict(id=rid, method="tree", depth=2, capacity=3, budget=2, goal=600,
                 phase_cap=1, limit=2, private_target=target, drafts={"": ["ab", "a"]},
                 scores={"": [["a", 800], ["ab", 500]]})
            for rid, target in (("R", "ab"), ("S", "a␃"))]


def first(view):
    from specsim.budget import Pick
    return tuple(Pick(o, 2) for o in view.offers[0].options[:1])


@pytest.mark.parametrize("link,end", [(0, 7), (1, 9)])
def test_one_public_decision_then_only_selected_paths(monkeypatch, link, end):
    actions = []
    original = Engine.run

    def observe(engine):
        nonlocal clock
        assert clock is None
        clock = engine.env
        return original(engine)

    class Private(str):
        def __len__(self):
            raise AssertionError("private target length")

        def __getitem__(self, key):
            actions.append(("target", clock.now))
            return super().__getitem__(key)

    class Tape(dict):
        def __getitem__(self, key):
            actions.append(("draft", clock.now))
            return super().__getitem__(key)

    def choose(view):
        actions.append(("select", clock.now))
        assert {f.name for f in fields(view)} == {"budget", "offers"}
        assert view.budget == 3 and isinstance(view.offers, tuple)
        a, b = view.offers
        assert {f.name for f in fields(a)} == {
            "request_id", "arrival", "root", "remaining", "round_id", "producer",
            "cap", "goal", "phase_cap", "options"}
        assert isinstance(a.options, tuple) and [o.score for o in a.options] == [800, 500]
        assert a.options[0].node.node_id == b.options[0].node.node_id
        with pytest.raises(FrozenInstanceError):
            a.options[0].score = 1
        with pytest.raises(FrozenInstanceError):
            a.options[0].node.path = "x"
        return first(view)

    clock = None
    monkeypatch.setattr(Engine, "run", observe)
    specs = members()
    specs[1].update(limit=1, drafts={"": ["a"]}, scores={"": [["a", 800]]})
    for r in specs:
        r.update(private_target=Private(r["private_target"]), drafts=Tape(r["drafts"]))
    events = simulate(specs, m=2, batch_budget=3, selector=choose, x=link, y=link)
    assert actions == [("draft", 2)]*2 + [("select", 2)] + [("target", 7+link)]*3
    sel, sent = find(events, "select"), find(events, "sent")
    assert find(events, "prepared")["seq"] < sel["seq"] < sent["seq"]
    assert (sel["rows"], sel["idle"], sel["score"]) == (3, 0, 800)
    if link:
        assert sel["seq"] < find(events, "create", stage="X")["seq"]
        assert find(events, "start", stage="X")["payload"] == sent["payload"]
    checks = find(events, "start", stage="V")["inputs"]
    assert [c["paths"] for c in checks] == [["a"], []]
    assert sent["payload"] == [{k: c[k] for k in ("request_id", "selected")} for c in checks]
    assert find(events, "retire", request_id="S")["reason"] == "resolved"
    works, steps, requests, summary = replay(events)
    assert len(works) == 2+2*link and clock.now == end
    assert [r["accepted"] for r in requests] == [1, 0]
    assert [r["output"] for r in requests] == ["ab", "a"]
    assert steps[0]["rows"] == summary["rows"] == 3
    assert summary["D_busy_us"] == 2 and summary["V_busy_us"] == 5


def test_same_public_start_real_continuation_and_gap_retirement():
    specs = members()
    specs[1].update(private_target="ab", drafts={"": ["a", "ab"], "a": []})
    base = simulate(specs, m=2, batch_budget=3, selector=first)
    specs[0]["private_target"] = "xy"
    changed = simulate(specs, m=2, batch_budget=3, selector=first)
    a, b = next((a, b) for a, b in zip(base, changed) if a != b)
    assert a["event"] == b["event"] == "target_read" and a["t_us"] == 7
    assert find(changed, "commit")["prefix"] == "x"
    assert find(changed, "draft_read", step=2, request_id="R")["snapshot"]["prefix"] == "x"
    assert not replay(changed)[3]["covered"]
    specs[1].update(drafts={"": ["ab", "a"], "a": ["ab"]},
                    scores={"": [["a", 800], ["ab", 500]], "a": [["ab", 300]]})
    changed = simulate(specs, m=2, batch_budget=3, selector=first)
    assert find(changed, "retire", step=2, request_id="S")["reason"] == "request_stopped"
    assert replay(changed)[3]["D_calls"] == 2
