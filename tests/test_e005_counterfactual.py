"""Paired interventions. Compare the entire public history before the changed read."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from e004_r1_probe import find
from specsim.batch_stats import replay
from specsim.batches import simulate

CASES = {c["id"]: c for c in json.loads(Path("experiments/E005/cases.json").read_text())["cases"]}
HAND = {
    "round_robin": ("a u ab uv", [3, 3], 2800, ["abc", "uvw"], [14, 14]),
    "global": ("a ab abc u", [4, 2], 3000, ["abcd", "uv"], [7, 21]),
    "progress": ("u uv uvw a", [2, 4], 2400, ["ab", "uvwx"], [21, 7]),
}


def run(case, policy):
    c = CASES[case]
    assert policy in c["policies"]
    args = {k: c[k] for k in ("m", "x", "y", "batch_budget")}
    events = simulate(c["requests"], case_id=case, selector=policy, **args)
    _, _, requests, total = replay(events)
    ar = simulate(c["requests"], m=c["m"], mode="ar", x=c["x"], y=c["y"])
    assert total["covered"]
    assert [r["output"] for r in requests] == [r["output"] for r in replay(ar)[2]]
    return [{k: v for k, v in e.items() if k != "case_id"} for e in events], requests


@pytest.mark.parametrize("policy", HAND)
def test_equal_physical_first_round_different_real_finish(policy):
    events, requests = run("B1", policy)
    order, rows, score, outputs, finish = HAND[policy]
    sel = find(events, "select")
    assert [p["path"] for p in sel["picks"]] == order.split()
    assert [a["rows"] for a in sel["allocations"]] == rows
    assert (sel["score"], sel["idle"], sel["rows"]) == (score, 0, 6)
    first = [e for e in events if e["step"] == 1]
    assert [e["stage"] for e in first if e["event"] == "start"] == ["D", "V"]
    assert [sum(e["event"] == k for e in first) for k in
            ("pending", "accept", "retire", "select")] == [8, 4, 8, 1]
    assert [e["prefix"] for e in first if e["event"] == "commit"] == outputs
    assert [r["stop_us"] for r in requests] == finish
    assert find(first, "sync")["t_us"] == 7
    assert find(first, "start", stage="V")["rows"] == 6
    assert [e["snapshot"]["prefix"] for e in events if e["event"] == "draft_read"
            and e["step"] == 2] == [s for s in outputs if len(s) < 4]


@pytest.mark.parametrize("policy", HAND)
@pytest.mark.parametrize("rid,totals,leaf,new", [
    ("R", (5, 4, 6), "progress", "ax"), ("S", (5, 6, 4), "global", "uy"),
])
def test_first_difference_and_reversal(policy, rid, totals, leaf, new):
    case = f"B2-{rid}"
    changed = deepcopy(CASES["B1"])
    changed["id"] = case
    spec = next(r for r in changed["requests"] if r["id"] == rid)
    spec["private_target"] = new + spec["private_target"][2:]
    assert CASES[case] == changed
    a, _ = run("B1", policy)
    b, _ = run(case, policy)
    old, different = next((x, y) for x, y in zip(a, b) if x != y)
    assert different == dict(old, token=new[-1])
    assert (old["event"], old["request_id"], old["t_us"], old["offset"]) == (
        "target_read", rid, 7, 1)
    assert find(b, "release", stage="V")["seq"] < old["seq"]
    first = [e for e in b if e["step"] == 1]

    def commits(stream):
        # Fewer private reads can shift even the unaffected member's sequence.
        return [dict(e, seq=None) for e in stream if e["event"] == "commit" and e["step"] == 1]

    changes = [y for x, y in zip(commits(a), commits(b), strict=True) if x != y]
    c, = changes
    assert (c["request_id"], c["prefix"], c["t_us"]) == (rid, new, 7)
    assert sum(len(e["tokens"]) for e in commits(b)) == dict(zip(HAND, totals))[policy]
    verdict = find(first, "verdict", request_id=rid)
    assert verdict["matched"] == [new[0]] and verdict["extra"] == new[1]
    assert verdict["reason"] == ("bonus" if policy == leaf else "correction")
    assert find(first, "retire", request_id=rid, path=new)["reason"] == "resolved"
    assert new not in [p["path"] for p in find(first, "select")["picks"]]
    later = find(b, "draft_read", request_id=rid, step=2)
    assert (later["snapshot"]["prefix"], later["t_us"]) == (new, 9)
