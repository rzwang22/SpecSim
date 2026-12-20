"""C. Offline enumeration of complete schedules within the clipped prefix family."""
import json
from pathlib import Path
import subprocess
import sys

import pytest


INPUT = Path("experiments/E007/cases.json")


def specimen(name, rate="exact2"):
    from experiments.E007.hindsight import enumerate_paths

    case, = [c for c in json.loads(INPUT.read_bytes())["cases"] if c["id"] == name]
    model, = [m for m in case["models"] if m["id"] == rate]
    return enumerate_paths(case, case["budgets"][0], model)


@pytest.mark.parametrize("name,rate,local,fastest", [
    ("main", "exact2", [4], [4]),
    ("main", "bucket2", [2, 0], [2, 0]),
    ("low", "exact2", [2, 0], [4]),
    ("low", "bucket2", [2, 0], [2, 0]),
])
def test_complete_prefix_family(name, rate, local, fastest):
    observed = specimen(name, rate)
    paths, states = observed["paths"], observed["states"]
    assert [p["ks"] for p in paths] == [[0, 0, 0], [1, 0, 0], [2, 0], [3, 0], [4]]
    exact = rate == "exact2"
    assert [p["drain_us"] for p in paths] == (
        [21, 21, 18, 18, 15] if exact else [21, 23, 18, 24, 19])
    assert len(states) == 7 and sum(len(s["quotes"]) for s in states) == 11
    assert [s["chosen"] for s in states] == [local[0], 0, 0, 0, 0, 0, 0]
    assert [q["numerator"] for q in states[0]["quotes"]] == (
        [2000, 2900, 3800, 4650, 5500] if name == "main" else [2000, 2900, 3800, 4400, 5000])
    assert [q["step_us"] for q in states[0]["quotes"]] == (
        [7, 9, 11, 13, 15] if exact else [7, 11, 11, 19, 19])
    assert observed["local_ks"] == local and observed["fastest_ks"] == [fastest]
    assert observed["regret_us"] == (3 if (name, rate) == ("low", "exact2") else 0)


def test_counterfactual_and_utility_tie():
    hidden = specimen("hidden")
    assert hidden["states"][0] == specimen("main")["states"][0]
    assert hidden["local_ks"] == [4, 0] and hidden["fastest_ks"] == [[2, 0]]
    assert hidden["regret_us"] == 2
    tie = specimen("tie")
    assert tie["local_ks"] == [0, 0] and tie["fastest_ks"] == [[1]]
    assert tie["regret_us"] == 3


def test_eos_no_progress_reward_and_nonempty_successors():
    eos = specimen("eos", "bucket2")
    assert [q["numerator"] for q in eos["states"][0]["quotes"]] == [2000, 2000, 2850]
    assert eos["local_ks"] == [0, 0] and eos["fastest_ks"] == [[2]]
    rich = specimen("rich", "bucket2")
    assert rich["local_ks"] == [2, 0, 1, 0]
    assert next(p for p in rich["paths"] if p["ks"] == rich["local_ks"])["drain_us"] == 30


@pytest.mark.parametrize("name", ["missing", "target", "fifo"])
def test_oracle_does_not_silently_drop_uncovered_or_waiting_members(name):
    with pytest.raises(ValueError):
        specimen(name, "bucket2")


def test_hindsight_jsonl_cli():
    data = subprocess.check_output([sys.executable, "-S", "experiments/E007/hindsight.py",
                                    "--config", str(INPUT)])
    rows = [json.loads(line) for line in data.splitlines()]
    assert [(r["case"], r["model"], r["budget"]) for r in rows] == [
        (c, m, 6) for c in ("main", "low") for m in ("exact2", "bucket2")]
    assert all(row == specimen(row["case"], row["model"]) for row in rows)
