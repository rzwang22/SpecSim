import pytest

from specsim.batch_data import Member
from specsim.batch_stats import replay
from specsim.batches import BatchController, simulate
from test_e004_members import request
from test_e004_protocol import pair


@pytest.mark.parametrize("field", ["request_id", "deps"])
def test_physical_identity_and_required_dependencies(field):
    events = simulate(pair(), mode="dual", x=1, y=1)
    if field == "request_id":
        next(e for e in events if e["event"] == "start")["request_id"] = "S"
    else:
        for e in events:
            e["deps"] = []
    with pytest.raises(ValueError):
        replay(events)


def test_same_work_same_path_wrong_owner():
    events = simulate([request("R", "ab", {"": "a"}), request("S", "x", {"": "a"}, 1)],
                      mode="single", m=2)
    accept = next(e for e in events if e["event"] == "accept")
    accept["request_id"] = "S"
    with pytest.raises(ValueError):
        replay(events)


def test_actual_accesses_and_decision_buffer(monkeypatch):
    actions = []
    original = BatchController.initialize
    verify = Member.verify
    returned = BatchController.returned

    def bind(controller, engine):
        nonlocal clock
        clock = engine.env
        original(controller, engine)

    def deferred(member, *args):
        result = verify(member, *args)
        assert result is None  # private decision does not cross the scheduling interface

    def receipt(controller, work):
        if controller.step == 1:
            actions.append(("Y", clock.now, controller.engine.requests["R"].prefix))
        returned(controller, work)

    class Private(str):
        def __len__(self):
            raise AssertionError("read private length")

        def __getitem__(self, key):
            assert key.stop == key.start + 1
            actions.append(("V", clock.now, key.start))
            return super().__getitem__(key)

    class Drafts(dict):
        def get(self, key, default=None):
            actions.append(("D", clock.now, key))
            return super().get(key, default)

    clock = None
    items = pair()
    items[0].update(private_target=Private("abcd"), drafts=Drafts(items[0]["drafts"]))
    monkeypatch.setattr(BatchController, "initialize", bind)
    monkeypatch.setattr(Member, "verify", deferred)
    monkeypatch.setattr(BatchController, "returned", receipt)
    events = simulate(items, mode="dual", d=7, v=3, x=1, y=1)
    assert actions == [("D", 7, ""), ("V", 11, 0), ("V", 11, 1), ("Y", 12, ""),
                       ("D", 23, "ab"), ("V", 27, 2), ("V", 27, 3)]
    assert replay(events)[2][0]["first_commit_us"] == 15


@pytest.mark.parametrize("event,stage", [("sent", "X"), ("returned", "Y")])
def test_transfer_cannot_be_visible_before_same_tick_release(event, stage):
    events = simulate(pair(), mode="dual", x=1, y=1)
    message = next(e for e in events if e["event"] == event)
    events.remove(message)
    index = next(i for i, e in enumerate(events) if e["event"] == "release" and e["stage"] == stage)
    events.insert(index, message)
    for seq, e in enumerate(events, 1):
        e["seq"] = seq
    with pytest.raises(ValueError):
        replay(events)


def test_single_batch_members_match_ar_individually():
    import json
    from pathlib import Path

    data = json.loads(Path("experiments/E004/cases.json").read_text())
    for case in data["cases"]:
        if case.get("modes") == ["single"]:
            items = data["workloads"][case["workload"]]
            outputs = []
            for mode in ("single", "ar"):
                stream = simulate(items, mode=mode, m=case["m"])
                outputs.append({e["request_id"]: e["prefix"] for e in stream if e["event"] == "stop"})
            assert outputs[0] == outputs[1]
