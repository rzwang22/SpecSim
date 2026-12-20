import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path("experiments/E008-R1").resolve()))
from orders import BAD, GOOD, probe_order


@pytest.mark.parametrize("name", GOOD)
def test_independent_interleaving(name):
    result = probe_order(name)
    assert result["moved"]
    assert result["audit"] == result["replay"] == "ok", result
    assert result["different_tables"] == []


@pytest.mark.parametrize("name", BAD)
def test_required_edges_still_hold(name):
    result = probe_order(name)
    assert result["audit"] != "ok" and result["replay"] != "ok", result


def test_concrete_exchange():
    raw = Path("results/E008-R1/c-source.jsonl").read_bytes()
    rows = list(map(json.loads, raw.splitlines()))
    assert [(e["t_us"], e["request_id"], e["prefix"]) for e in rows if e["event"] == "commit"] == [
        (5, "B", "c"),
        (5, "A", "a"),
        (10, "A", "ab"),
        (10, "B", "cd"),
    ]
    assert sum(e["duration_us"] for e in rows if e["event"] == "start") == 10
