"""Hand checkpoints for the input-only model, independent of event reconstruction."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from e006_probe import b1


FIXED = dict(kind="fixed", unit="us", version=1, us=5)
EXACT = dict(kind="exact", unit="us", version=1, a=1, b=2)
BUCKET = dict(EXACT, kind="bucket", buckets=[1, 2, 4, 8], fallback_us=3)


@pytest.mark.parametrize("policy,budget,logical,rounded,finish", [
    ("ar_single", None, [2, 2, 2, 2], [2, 2, 2, 2], [20, 20, 20]),
    ("round_robin", 2, [2, 2, 2, 2], [2, 2, 2, 2], [28, 28, 28]),
    ("round_robin", 4, [4, 2, 2], [4, 2, 2], [21, 25, 25]),
    ("round_robin", 6, [6, 2], [8, 2], [14, 22, 26]),
])
def test_input_only_matrix(policy, budget, logical, rounded, finish):
    from experiments.E006.reference import reference

    for rate, end in zip([FIXED, EXACT, BUCKET], finish, strict=True):
        result = reference(b1(), policy, budget, rate)
        assert result["covered"] and result["drain_us"] == result["mean_completion_us"] == end
        assert [w["L"] for w in result["shapes"]] == logical
        assert [w["P"] for w in result["shapes"]] == (rounded if rate == BUCKET else logical)
        assert [r["output"] for r in result["requests"].values()] == ["abcd", "uvwx"]
        assert sum(stage == "D" for _, stage, *_ in result["works"]) == (len(logical) if budget else 0)


def test_nonempty_second_tree_and_cost_perturbations():
    from experiments.E006.reference import reference

    cases = json.loads(Path("experiments/E006/cases.json").read_bytes())["cases"]
    rich = next(case for case in cases if case["id"] == "rich")
    for rate, end in [(EXACT, 26), (BUCKET, 30)]:
        rows = reference(rich, "round_robin", 6, rate)
        assert [s["member_rows"] for s in rows["shapes"]] == [[3, 3], [2, 2]]
        assert rows["drain_us"] == end
    for b in (1, 2, 3):
        t4, t6 = [reference(b1(), "round_robin", n, dict(BUCKET, b=b))["drain_us"] for n in (4, 6)]
        assert t6 - t4 == 2*b - 3
    for buckets, end in [([1, 2, 4, 6, 8], 22), ([1, 2, 4], 25)]:
        rows = reference(b1(), "round_robin", 6, dict(BUCKET, buckets=buckets))
        assert rows["drain_us"] == end
        assert rows["shapes"][0]["fallback"] is (max(buckets) < 6)


@pytest.mark.parametrize("target,expected_offset,end", [(True, 1, 19), (False, 0, 2)])
def test_oracle_abort(target, expected_offset, end):
    from experiments.E006.reference import reference

    case = b1()
    if target:
        case["requests"][0]["private_target"] = "a"
    else:
        del case["requests"][0]["drafts"][""]
        del case["requests"][0]["scores"][""]
    result = reference(case, "round_robin", 6, BUCKET)
    assert not result["covered"] and result["mean_completion_us"] is None
    assert result["drain_us"] == end and result["requests"]["R"]["gap_offset"] == expected_offset
    assert result["requests"]["R"]["output"] == ("a" if target else "")


def test_oracle_fifo_positive_link_and_zero_limit():
    from experiments.E006.reference import reference

    specs = [dict(id=r, private_target=t, limit=n, method="tree", depth=1, budget=1,
                  drafts={"": [], "a": [], "ab": [], "x": []}, scores={}, goal=0, phase_cap=0)
             for r, t, n in [("P", "␃", 3), ("Q", "abc", 3), ("T", "xy", 2), ("Z", "", 0)]]
    case = dict(m=2, d=2, x=1, y=2, requests=specs)
    for policy, budget, dt in [("ar_single", None, 5), ("global", 2, 10)]:
        result = reference(case, policy, budget, BUCKET)
        rows = result["requests"]
        assert [r["stop_us"] for r in rows.values()] == [dt, 3*dt, 3*dt, 0]
        assert result["mean_completion_us"] == 7*dt/4
        assert rows["T"]["wait_us"] == dt and rows["T"]["slot"] == 0
        assert [group for _, stage, _, _, group in result["works"] if stage == "V"] == [
            ["P", "Q"], ["T", "Q"], ["T", "Q"]]


def test_reference_has_no_simulator_dependency():
    subprocess.run([sys.executable, "-S", "-c", """
import sys
from experiments.E006.reference import reference
assert 'simpy' not in sys.modules
assert not any(m.startswith('specsim') for m in sys.modules)
"""], check=True)
