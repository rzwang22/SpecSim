"""Stage B checks of boundaries between private execution and visible results."""
import pytest

from specsim.batches import simulate
from test_e004_members import pick, request


def pair():
    return [request("R", "abcd", {"": "a", "ab": "c", "x": "b", "xbc": "d"}, 4),
            request("S", "wxyz", {"": "w", "wx": "y"}, 4)]


def test_slow_parallel_d_delays_commit_not_target_read():
    events = simulate(pair(), mode="dual", d=7, v=3, x=1, y=1)
    assert [pick(events, k)[0]["t_us"] for k in
            ("draft_read", "sent", "target_read", "verdict", "returned", "sync", "commit", "swap")] == [
                7, 8, 11, 11, 12, 15, 15, 15]
    assert [e["t_us"] for e in pick(events, "sync")] == [15, 23, 31, 36]
    assert [e["t_us"] for e in pick(events, "draft_read")] == [7, 15, 23, 31]
    assert [e["target"] for e in pick(events, "step")] == list("ABAB")
    assert [e["prepared"] for e in pick(events, "step")] == [False, True, True, True]


def test_no_duration_invented_for_zero_transfers():
    events = simulate(pair(), mode="dual")
    assert len(pick(events, "sent")) == len(pick(events, "returned")) == 4
    assert {e["stage"] for e in pick(events, "start")} == {"D", "V"}
    assert events[-1]["t_us"] == 22


def test_ar_has_no_draft_or_link_and_no_future_reads():
    events = simulate(pair(), mode="ar", x=2, y=3)
    assert [e["stage"] for e in pick(events, "start")] == ["V"] * 8
    assert not pick(events, "sent") and not pick(events, "returned")
    assert [e["prefix"] for e in pick(events, "stop")] == ["abcd", "wxyz"]


def test_conflict_arbitrated_and_still_hides_return():
    events = simulate(pair(), mode="dual", shared=True, x=1, y=1)
    assert [(e["stage"], e["t_us"]) for e in pick(events, "start")][:5] == [
        ("D", 0), ("X", 2), ("V", 3), ("D", 8), ("Y", 8)]
    assert [e["t_us"] for e in pick(events, "ready") if e["stage"] == "D"][:2] == [0, 3]
    assert events[-1]["t_us"] == 33


@pytest.mark.parametrize("requests", [[], [request("zero", "", {}, 0)]])
def test_no_active_requests(requests):
    events = simulate(requests, mode="dual")
    assert events[-1]["event"] == "end" and events[-1]["t_us"] == 0
    assert not pick(events, "admit") and not pick(events, "start")
    assert len(pick(events, "stop")) == len(requests)


@pytest.mark.parametrize("which", ["target", "draft", "parallel"])
def test_missing_tapes_and_stopping_waiters(which):
    items = pair() + [request("wait", "ab", {"": "a"})]
    if which == "target":
        items[0]["private_target"] = "a"
    else:
        items[int(which == "parallel")]["drafts"] = {}
    events = simulate(items, mode="dual", x=1, y=1)
    gap, = pick(events, "gap")
    assert gap["offset"] == int(which == "target")
    assert gap["request_id"] == ("S" if which == "parallel" else "R")
    assert len(pick(events, "stop")) == 3
    assert len(pick(events, "release")) == len(pick(events, "start"))
    assert not events[-1]["covered"]
    assert events[-1]["t_us"] == (2 if which == "draft" else 9)
    assert [e["prefix"] for e in pick(events, "commit")] == {
        "draft": [], "target": ["a"], "parallel": ["ab"]}[which]


def test_legitimate_miss_verifies_one_row():
    events = simulate([request("R", "r", {"": []}, 1, method="tree")], mode="dual", x=1, y=1)
    assert events[-1]["covered"] and pick(events, "verdict")[0]["reason"] == "ar"
    assert pick(events, "draft_read")[0]["status"] == "miss"
    assert [e["rows"] for e in pick(events, "start") if e["stage"] == "V"] == [1]
