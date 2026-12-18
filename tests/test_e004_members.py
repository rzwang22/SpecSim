import pytest

from specsim.batches import simulate
from specsim.engine import Engine


def request(rid, target, drafts, limit=2, **options):
    return dict(id=rid, private_target=target, limit=limit, drafts=drafts, **options)


def pick(events, event):
    return [e for e in events if e["event"] == event]


@pytest.mark.parametrize("target,output", [("ab", "ab"), ("␃", "␃")])
def test_one_clock_two_members_and_one_bill(monkeypatch, target, output):
    clocks = []
    original = Engine.run

    def observed(engine):
        clocks.append(engine.env)
        return original(engine)

    monkeypatch.setattr(Engine, "run", observed)
    events = simulate([request("R", target, {"": "a"}), request("S", "xy", {"": "a", "x": "y"})],
                      mode="single", m=2)
    assert len(clocks) == 1 and clocks[0].now == 14
    assert [(e["t_us"], e["stage"], e["members"], e["duration_us"]) for e in pick(events, "start")] == [
        (0, "D", ["R", "S"], 2), (2, "V", ["R", "S"], 5), (7, "D", ["S"], 2), (9, "V", ["S"], 5)]
    assert [(e["t_us"], e["request_id"], e["prefix"]) for e in pick(events, "commit")] == [
        (7, "R", output), (7, "S", "x"), (14, "S", "xy")]
    assert [(e["request_id"], e["reason"]) for e in pick(events, "stop")] == [
        ("R", "eos" if target == "␃" else "limit"), ("S", "limit")]
    checks = [e for e in pick(events, "start") if e["stage"] == "V"]
    assert [e["rows"] for e in checks] == [4, 2]
    a, b = checks[0]["inputs"]
    assert a["request_id"] != b["request_id"]
    assert a["producer"] == b["producer"] and a["paths"] == b["paths"] == ["a"]
    assert [(e["request_id"], e["path"]) for e in pick(events, "accept")] == (
        [("R", "a")] if output == "ab" else []) + [("S", "xy")]


def test_unequal_tree_sizes_same_work():
    events = simulate([request("R", "abc", {"": ["ax", "a", "ab"]}, 3, method="tree", depth=2),
                       request("S", "ax", {"": "a"})], mode="single", m=2)
    d, v = pick(events, "start")
    assert v["rows"] == 6 and [i["rows"] for i in v["inputs"]] == [4, 2]
    assert [e["prefix"] for e in pick(events, "commit")] == ["abc", "ax"]
    assert [e["t_us"] for e in pick(events, "release")] == [2, 7]
    assert len({e["work_id"] for e in pick(events, "pending")}) == 1
    assert len({(e["request_id"], e["node_id"]) for e in pick(events, "pending")}) == 4


def test_budget_and_identity_errors():
    r = request("R", "ab", {"": "a"})
    with pytest.raises(ValueError):
        simulate([r, r], mode="single", m=2)
    with pytest.raises(ValueError):
        simulate([r | dict(budget=1)], mode="single")
