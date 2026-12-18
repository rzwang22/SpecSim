"""C hand calculations from physical intervals and visible requests, without replay."""
from collections import Counter

import pytest

from specsim.batches import simulate
from test_e004_members import pick, request
from test_e004_protocol import pair


def starts(events, stage):
    return [e for e in pick(events, "start") if e["stage"] == stage]


def ticks(events, stage):
    releases = {e["work_id"]: e["t_us"] for e in pick(events, "release")}
    occupied = set()
    for start in starts(events, stage):
        t = start["t_us"]
        end = releases[start["work_id"]]
        assert end - t == start["duration_us"]
        assert occupied.isdisjoint(range(t, end))
        occupied.update(range(t, end))
    return occupied


@pytest.mark.parametrize("d,v,link,serial_times,dual_times,overlap,hidden_return", [
    (2, 5, 1, [9, 18, 27, 36], [9, 16, 23, 30], 6, 0),
    (7, 3, 1, [12, 24, 36, 48], [15, 23, 31, 36], 9, 3),
    (3, 3, 1, [8, 16, 24, 32], [8, 13, 18, 23], 9, 0),
    (2, 5, 0, [7, 14, 21, 28], [7, 12, 17, 22], 6, 0),
])
def test_serial_and_dual_share_work(d, v, link, serial_times, dual_times, overlap, hidden_return):
    for mode, times in (("serial", serial_times), ("dual", dual_times)):
        events = simulate(pair(), mode=mode, d=d, v=v, x=link, y=link)
        assert events[-1]["covered"] and events[-1]["t_us"] == times[-1]
        assert [e["t_us"] for e in pick(events, "sync")] == times
        assert [e["t_us"] for e in pick(events, "commit")] == times
        assert [e["prefix"] for e in pick(events, "commit")] == ["ab", "wx", "abcd", "wxyz"]
        assert [e["batch_id"] for e in starts(events, "V")] == list("ABAB")
        assert [e["rows"] for e in starts(events, "V")] == [2] * 4
        assert [e["batch_id"] for e in starts(events, "D")] == list("ABAB")
        assert len(pick(events, "sent")) == len(pick(events, "returned")) == 4
        assert Counter(e["stage"] for e in pick(events, "start")) == Counter(
            D=4, V=4, X=4 * link, Y=4 * link)
        busy = {s: ticks(events, s) for s in "DVXY"}
        assert [len(busy[s]) for s in "DVXY"] == [4*d, 4*v, 4*link, 4*link]
        assert len(busy["D"] & busy["V"]) == (overlap if mode == "dual" else 0)
        assert len(busy["D"] & busy["Y"]) == (hidden_return if mode == "dual" else 0)
        assert not busy["X"] & busy["Y"]


def test_prepared_tail_before_fallback():
    items = [request("R", "ab", {"": "a"}),
             request("S", "wxyzuv", {"": "w", "wx": "y", "wxyz": "u"}, 6)]
    for mode, times in (("serial", [9, 18, 27, 36]), ("dual", [9, 16, 25, 34])):
        events = simulate(items, mode=mode, x=1, y=1)
        assert [e["target"] for e in pick(events, "step")] == list("ABBB")
        assert [e["t_us"] for e in pick(events, "sync")] == times
        assert [e["prefix"] for e in pick(events, "stop")] == ["ab", "wxyzuv"]
        assert len(ticks(events, "D") & ticks(events, "V")) == (2 if mode == "dual" else 0)
        if mode == "dual":
            assert [e["prepared"] for e in pick(events, "step")] == [False, True, False, False]
            assert [e["fallback"] for e in pick(events, "step")] == [False, False, True, True]
            assert [e["t_us"] for e in starts(events, "D")] == [0, 3, 16, 25]
            assert starts(events, "V")[1]["inputs"][0]["producer"] == starts(events, "D")[1]["work_id"]


@pytest.mark.parametrize("mode", ["dual", "serial"])
def test_one_batch_no_empty_work(mode):
    events = simulate(pair()[:1], mode=mode, x=1, y=1)
    assert [e["t_us"] for e in pick(events, "commit")] == [9, 18]
    assert all(e["batch_id"] == "A" and e["members"] == ["R"] for e in pick(events, "start"))
    assert ticks(events, "D").isdisjoint(ticks(events, "V"))


def test_fifo_replacement_is_new_and_drafts_only_after_send():
    items = [request(str(i), "abcd", {"": "a", "ab": "c"}, limit)
             for i, limit in enumerate((2, 4, 4, 4, 2))]
    events = simulate(items, mode="dual", m=2, x=1, y=1)
    first, second, *_ = pick(events, "step")
    assert first["slots"] == {"A": ["0", "2"], "B": ["1", "3"]}
    assert set(second["slots"]["A"]) == {"2", "4"} and second["slots"]["B"] == ["1", "3"]
    assert [(e["request_id"], e["t_us"]) for e in pick(events, "admit")] == [
        ("0", 0), ("1", 0), ("2", 0), ("3", 0), ("4", 9)]
    assert [e["t_us"] for e in pick(events, "sync")] == [9, 16, 23, 30]
    assert {e["request_id"]: e["t_us"] for e in pick(events, "stop")} == {
        "0": 9, "1": 30, "2": 23, "3": 30, "4": 23}
    assert [e["rows"] for e in starts(events, "V")] == [4, 4, 4, 4]
    assert len(starts(events, "D")) == 4
    assert [len(ticks(events, s)) for s in "DVXY"] == [8, 20, 4, 4]
    replacement, = [e for e in starts(events, "D") if "4" in e["members"]]
    assert replacement["t_us"] == 10
    assert {i["request_id"]: i["prefix"] for i in replacement["inputs"]} == {"2": "ab", "4": ""}
    assert [(e["t_us"], e["prefix"]) for e in pick(events, "commit")
            if e["request_id"] == "4"] == [(23, "ab")]


def test_single_private_intervention_preserves_other_prepared_batch():
    changed = pair()
    changed[0]["private_target"] = "xbcd"
    control, intervention = [simulate(items, mode="dual", x=1, y=1) for items in (pair(), changed)]
    i = next(i for i, (a, b) in enumerate(zip(control, intervention)) if a != b)
    for stream, token, prefix, output in ((control, "a", "ab", "abcd"),
                                          (intervention, "x", "x", "xbcd")):
        read = stream[i]
        assert (read["event"], read["t_us"], read["token"]) == ("target_read", 8, token)
        commit = pick(stream, "commit")[0]
        assert (commit["t_us"], commit["prefix"]) == (9, prefix)
        next_read = pick(stream, "draft_read")[2]
        assert (next_read["request_id"], next_read["t_us"], next_read["snapshot"]["prefix"]) == (
            "R", 12, prefix)
        first_b = starts(stream, "V")[1]["inputs"][0]
        assert first_b["producer"] == starts(stream, "D")[1]["work_id"] and first_b["paths"] == ["w"]
        assert {e["request_id"]: e["prefix"] for e in pick(stream, "stop")} == {"R": output, "S": "wxyz"}


def test_eos_early_exit_keeps_prepared_survivor():
    items = pair()
    items[0]["private_target"] = "a␃cd"
    events = simulate(items, mode="dual", x=1, y=1)
    assert [(e["request_id"], e["t_us"], e["prefix"], e["reason"]) for e in pick(events, "stop")] == [
        ("R", 9, "a␃", "eos"), ("S", 25, "wxyz", "limit")]
    assert [e["t_us"] for e in starts(events, "D")] == [0, 3, 16]
    assert [e["members"] for e in starts(events, "V")] == [["R"], ["S"], ["S"]]


def test_mixed_acceptance_in_parallel_batch():
    items = [request("0", "ab", {"": "a"}), pair()[1], request("2", "xy", {"": "a", "x": "y"})]
    events = simulate(items, mode="dual", m=2, x=1, y=1)
    assert [(e["request_id"], e["matched"], e["extra"]) for e in pick(events, "verdict")[:2]] == [
        ("0", ["a"], "b"), ("2", [], "x")]
    assert [e["members"] for e in starts(events, "V")] == [["0", "2"], ["S"], ["2"], ["S"]]
    assert [(e["request_id"], e["t_us"], e["prefix"]) for e in pick(events, "stop")] == [
        ("0", 9, "ab"), ("2", 23, "xy"), ("S", 30, "wxyz")]


@pytest.mark.parametrize("d,sync,tied", [(3, [8, 13, 18, 23], "V"), (4, [9, 14, 19, 24], "Y")])
def test_reversed_real_registration_at_ties(d, sync, tied):
    normal, reverse = [], []
    args = dict(mode="dual", d=d, v=3, x=1, y=1)
    events = simulate(pair(), registrations=normal, **args)
    assert events == simulate(pair(), registrations=reverse, reverse=True, **args)
    assert [e["t_us"] for e in pick(events, "sync")] == sync
    assert [e["t_us"] for e in pick(events, "commit")] == sync
    assert len(normal) == len(reverse) == 16
    for i, v in enumerate(starts(events, "V")):
        t = v["t_us"]
        assert starts(events, "Y")[i]["t_us"] == t + 3
        if i < 3:
            assert {e["stage"] for e in pick(events, "release") if e["t_us"] == t + d} == {"D", tied}
            a, b = [[e for e in trace if e["t_us"] == t] for trace in (normal, reverse)]
            assert [e["stage"] for e in a] == ["V", "D"]
            assert a == b[::-1]
    assert [e for e in normal if e["stage"] == "Y"] == [e for e in reverse if e["stage"] == "Y"]
