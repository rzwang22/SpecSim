"""B3–B5 hand checkpoints, including lost replay coverage."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from e004_r1_probe import find
from e005_gaps import check_gaps
from specsim.batch_stats import replay
from specsim.batches import simulate


CONFIG = Path(__file__).resolve().parents[1] / "experiments/E005/cases.json"
CASES = {c["id"]: c for c in json.loads(CONFIG.read_text())["cases"]}
POLICIES = ("round_robin", "global", "progress")


def run(name, policy="global", *, shuffle=False, gap=False):
    case = deepcopy(CASES[name])
    assert policy in case["policies"]
    specs = case["requests"]
    if shuffle:
        for spec in specs:
            for table in (spec["drafts"], spec["scores"]):
                for paths in table.values():
                    paths.reverse()
    options = {k: case[k] for k in ("m", "x", "y")}
    events = simulate(specs, batch_budget=case["batch_budget"], selector=policy, **options)
    _, _, requests, total = replay(events)
    check_gaps(specs, events, requests)
    assert total["covered"] is not gap
    if not gap:
        ar = simulate(specs, mode="ar", **options)
        assert not any(e["event"] == "select" for e in ar)
        assert [(r["request_id"], r["output"]) for r in requests] == [
            (r["request_id"], r["output"]) for r in replay(ar)[2]]
    return events


def test_b3_budget_moves_with_verified_prefixes():
    events = run("B3")
    first, second = [e for e in events if e["event"] == "select"]
    assert [[a["rows"] for a in e["allocations"]] for e in (first, second)] == [[4, 2], [2, 4]]
    assert [a["root"] for a in second["allocations"]] == ["abcd", "uv"]
    assert [p["path"] for p in second["picks"]] == ["uvw", "abcde", "uvwx", "uvwxy"]
    assert second["score"] == 3250
    assert [e["snapshot"]["depth"] for e in events if e["event"] == "draft_read"] == [3, 3, 2, 3]
    assert ["".join(e["tokens"]) for e in events if e["event"] == "commit"] == [
        "abcd", "uv", "ef", "wxyz"]
    verdicts = [e for e in events if e["event"] == "verdict"]
    assert [e["reason"] for e in verdicts] == ["bonus"] * 4
    assert (verdicts[2]["matched"], verdicts[2]["extra"]) == (["abcde"], "f")
    assert find(events, "retire", path="abcdef")["reason"] == "resolved"
    total = replay(events)[3]
    assert [total[k] for k in ("D_calls", "V_calls", "rows", "accepted", "output_tokens",
                               "drain_us")] == [2, 2, 12, 8, 12, 14]


def test_b4_swapped_children_only_change_affected_request():
    main, swap = run("B4-main"), run("B4-swap")
    for events, child, prefix, reason in ((main, "ab", "abc", "bonus"),
                                          (swap, "ax", "ab", "correction")):
        inputs = find(events, "start", stage="V")["inputs"]
        assert [(i["rows"], i["paths"]) for i in inputs] == [(3, ["a", child]), (2, ["u"])]
        result = find(events, "commit", request_id="R")
        assert (result["prefix"], result["reason"]) == (prefix, reason)
        assert find(events, "draft_read", step=2)["snapshot"]["prefix"] == prefix
        assert find(events, "commit", request_id="S")["prefix"] == "uv"
    for event in ("verdict", "commit", "stop"):
        # R accepts one fewer edge in swap, shifting later absolute sequence numbers.
        left, right = [find(log, event, request_id="S").copy() for log in (main, swap)]
        left.pop("seq")
        right.pop("seq")
        assert left == right


def test_b4_match_second_sibling():
    events = run("B4-sibling")
    assert find(events, "start", stage="V")["inputs"][0]["paths"] == ["a", "ab", "ax"]
    result = find(events, "verdict", request_id="R")
    assert (result["matched"], result["reason"], result["extra"]) == (["a", "ax"], "bonus", "c")


@pytest.mark.parametrize("case,phase_left,final_left", [
    ("B5-low", [0, 0], [0, 0]), ("B5-cap", [1100, 1200], [0, 1200]),
])
def test_b5_phase_limit_expires_before_global_fill(case, phase_left, final_left):
    event = find(run(case, "progress"), "select")
    assert [(p["path"], p["phase"]) for p in event["picks"]] == [
        ("a", 1), ("u", 1), ("ab", 2), ("abc", 2)]
    assert [a["phase_left"] for a in event["allocations"]] == phase_left
    assert [a["final_left"] for a in event["allocations"]] == final_left
    assert [a["rows"] for a in event["allocations"]] == [4, 2]


@pytest.mark.parametrize("policy", POLICIES)
def test_b5_root_reservation_and_infeasibility(policy):
    events = run("B5-root", policy)
    decision = find(events, "select")
    assert (decision["picks"], decision["rows"], decision["idle"]) == ([], 2, 0)
    assert [e["reason"] for e in events if e["event"] == "verdict"] == ["ar", "ar"]
    records = []
    with pytest.raises(ValueError, match="infeasible"):
        simulate(CASES["B5-root"]["requests"], m=2, batch_budget=1, selector=policy, events=records)
    assert not records


@pytest.mark.parametrize("policy", POLICIES)
def test_b5_hard_cap_and_exhausted_pool_no_padding(policy):
    events = run("B5-idle", policy)
    decision = find(events, "select")
    assert [(a["rows"], len(a["candidates"])) for a in decision["allocations"]] == [(2, 2), (2, 1)]
    assert (decision["rows"], decision["idle"], decision["score"]) == (4, 4, 1500)
    assert find(events, "start", stage="V")["rows"] == 4
    assert replay(events)[3]["V_busy_us"] == 5


@pytest.mark.parametrize("policy", POLICIES)
def test_b5_zero_score_and_explicit_empty_pool(policy):
    events = run("B5-zero", policy)
    decision = find(events, "select")
    assert [p["path"] for p in decision["picks"]] == ["a"]
    assert decision["idle"] == 3
    assert find(events, "verdict", request_id="R")["reason"] == "bonus"
    assert find(events, "verdict", request_id="S")["reason"] == "ar"


@pytest.mark.parametrize("policy", POLICIES)
def test_b5_same_local_ids_and_score_ties_ignore_input_order(policy):
    events = run("B5-tie", policy)
    assert events == run("B5-tie", policy, shuffle=True)
    first = find(events, "select")
    r, s = first["allocations"]
    assert r["candidates"] == s["candidates"]
    expected = ([("R", "a"), ("S", "a"), ("R", "ab"), ("S", "ab")] if policy == "round_robin"
                else [("R", "a"), ("R", "ab"), ("R", "b"), ("S", "a")])
    assert [(p["request_id"], p["path"]) for p in first["picks"]] == expected


@pytest.mark.parametrize("policy", POLICIES)
def test_b5_selected_and_unselected_eos_at_same_prefix(policy):
    events = run("B5-eos", policy)
    r, s = replay(events)[2]
    assert r["output"] == s["output"] == "a␃"
    assert r["stop_reason"] == s["stop_reason"] == "eos"
    assert [r["accepted"], s["accepted"]] == [2, 1]
    assert find(events, "verdict", request_id="R")["reason"] == "accepted"
    assert find(events, "verdict", request_id="S")["extra"] == "␃"
    assert max(e["offset"] for e in events if e["event"] == "target_read") == 1


def test_b5_replacement_preserves_arrival_order_despite_slot_order():
    events = run("B5-FIFO", "progress")
    t = find(events, "admit", request_id="T")
    assert (t["slot"], t["t_us"]) == (0, 9)
    assert find(events, "recycle", request_id="R")["seq"] < t["seq"]
    assert find(events, "start", stage="D", step=2)["members"] == ["T", "S"]
    decision = find(events, "select", step=2)
    assert [(a["request_id"], a["root"], a["round_id"], a["cap"], a["goal"], a["phase_cap"])
            for a in decision["allocations"]] == [("S", "uv", 2, 3, 700, 1), ("T", "", 1, 4, 700, 2)]
    assert [(p["path"], p["score"], p["phase"]) for p in decision["picks"]] == [
        ("uvw", 700, 1), ("t", 700, 1)]
    for step in (1, 2):
        assert find(events, "select", step=step)["seq"] < find(events, "create", stage="X", step=step)["seq"]
        x = find(events, "start", stage="X", step=step)
        assert x["payload"] == find(events, "sent", step=step)["payload"]
        assert x["source"] == find(events, "select", step=step)["producer"]
        assert find(events, "release", stage="V", step=step)["t_us"] == step * 9 - 1
        assert find(events, "sync", step=step)["t_us"] == step * 9
    assert replay(events)[3]["drain_us"] == 18


@pytest.mark.parametrize("case,reason,prefix,offset,end", [
    ("B5-target", "target_uncovered", "a", 1, 7),
    ("B5-missing", "draft_uncovered", "", 0, 2),
    ("B5-short", "draft_uncovered", "", 2, 2),
    ("B5-short-next", "draft_uncovered", "abcd", 5, 9),
])
def test_b5_gaps_stop_at_confirmed_output(case, reason, prefix, offset, end):
    events = run(case, gap=True)
    gap = find(events, "gap")
    assert (gap["reason"], gap["confirmed"], gap["offset"]) == (reason, prefix, offset)
    assert replay(events)[3]["drain_us"] == end
    if reason == "draft_uncovered":
        assert not any(e["event"] == "select" and e["step"] == gap["step"] for e in events)
    if case == "B5-missing":
        assert find(events, "retire", request_id="S")["reason"] == "request_stopped"
