"""B. Predeclared public choices, real clocks and counterexamples."""
import json
from pathlib import Path

import pytest

from specsim.batches import simulate
from specsim.shape_tables import tables


CONFIG = Path("experiments/E007/cases.json")
CASES = {c["id"]: c for c in json.loads(CONFIG.read_bytes())["cases"]}


def run(group, model, selector="efficiency", b=6, **kwargs):
    case = CASES[group]
    rate = next(m.copy() for m in case["models"] if m["id"] == model)
    del rate["id"]
    return simulate(case["requests"], selector=selector, m=case["m"], batch_budget=b,
                    x=case.get("x", 0), y=case.get("y", 0), v=rate, **kwargs)


def decisions(stream):
    return [e["analysis"] for e in stream if e["event"] == "select"]


@pytest.mark.parametrize("group,model,times,ks,end,trim", [
    ("main", "exact2", [7, 9, 11, 13, 15], [4], 15, 15),
    ("main", "bucket2", [7, 11, 11, 19, 19], [2, 0], 18, 19),
    ("main", "six", [7, 11, 11, 15, 15], [4], 15, 15),
    ("main", "max4", [7, 11, 11, 16, 18], [2, 0], 18, 18),
    ("main", "fixed", [7]*5, [4], 7, 7),
    ("low", "exact2", [7, 9, 11, 13, 15], [2, 0], 18, 15),
])
def test_hand_comparisons(group, model, times, ks, end, trim):
    order = []
    events = run(group, model, registrations=order)
    plans = decisions(events)
    assert [a["chosen"] for a in plans] == ks
    assert [q["step_us"] for q in plans[0]["quotes"]] == times
    s = 600 if group == "low" else 850
    assert [q["numerator"] for q in plans[0]["quotes"]] == [2000, 2900, 3800, 3800+s, 3800+2*s]
    assert [r["stage"] for r in order] == ["D", "V"]*len(ks)
    ledger = tables(events)
    assert [r["sync_us"] for r in ledger["steps"]] == ([end] if len(ks) == 1 else [11, end])
    assert [r["output"] for r in ledger["requests"]] == ["abc", "uvw"]
    assert events[-1]["t_us"] == end
    assert run(group, model, "trim")[-1]["t_us"] == trim
    assert run(group, model, "global")[-1]["t_us"] == trim


@pytest.mark.parametrize("model,first,finish", [("exact2", 15, 20), ("bucket2", 11, 18)])
def test_private_counterfactual(model, first, finish):
    a, b = [], []
    left = run("main", model, registrations=a)
    right = run("hidden", model, registrations=b)
    i = next(i for i, (x, y) in enumerate(zip(left, right)) if x != y)
    assert left[:i] == right[:i]
    assert a[:2] == b[:2]
    assert [(e["event"], e["t_us"], e["offset"], e["token"]) for e in (left[i], right[i])] == [
        ("target_read", first, 1, "b"), ("target_read", first, 1, "x")]
    assert right[-1]["t_us"] == finish
    assert any(e["event"] == "draft_read" and e["snapshot"]["prefix"] == "ax" for e in right)


def test_rich_changes_root_and_k():
    stream = run("rich", "bucket2")
    assert [a["chosen"] for a in decisions(stream)] == [2, 0, 1, 0]
    assert [r["sync_us"] for r in tables(stream)["steps"]] == [11, 18, 25, 30]
    assert [e["snapshot"]["prefix"] for e in stream if e["event"] == "draft_read"] == [
        "", "", "ab", "uv", "abc", "abcde"]
    assert [tables(run("rich", "bucket2", p))["summary"][0]["mean_completion_us"]
            for p in ("trim", "efficiency")] == [24.5, 24]


@pytest.mark.parametrize("s,k", [(399, 0), (400, 0), (401, 1)])
def test_tie_by_cost(s, k):
    spec = dict(CASES["tie"]["requests"][0], scores={"": [["a", s]]})
    events = simulate([spec], selector="efficiency", batch_budget=2, v=dict(kind="exact"))
    assert decisions(events)[0]["chosen"] == k


@pytest.mark.parametrize("model,expected", [("fixed", 2), ("bucket2", 0)])
def test_eos_has_no_increment(model, expected):
    a = decisions(run("eos", model))[0]
    assert [q["numerator"] for q in a["quotes"]] == [2000, 2000, 2850]
    assert a["chosen"] == expected


def test_no_monotone_assumption_and_large_integers():
    from specsim.prefix import best
    def winner(values):
        return best([dict(numerator=n, step_us=t, L=2+i, k=i) for i, (n, t) in enumerate(values)])
    assert winner([(2000, 5), (2100, 20), (2200, 4)]) == 2
    assert winner([(2000, 5), (2000, 5)]) == 0
    n = 10**30
    assert winner([(2000, 2*n), (3000, 3*n-1)]) == 1
    assert winner([(2000, 2*n), (3000, 3*n)]) == 0


def test_root_only_and_fallback():
    for b in (2, 4, 5, 6):
        plan = decisions(run("budget", "pen7", b=b))[0]
        assert plan["chosen"] == (0 if b == 2 else 2)
        q = plan["quotes"][-1]
        assert q["fallback"] == (b > 4)
        assert q["penalty_us"] == (7 if b > 4 else 0)


def test_matrix(tmp_path):
    from specsim.e007 import run as execute
    execute(CONFIG, tmp_path / "out")
    meta = json.loads((tmp_path / "out/manifest.json").read_bytes())
    assert meta["trials"] == 252 and meta["comparisons"] == 215
