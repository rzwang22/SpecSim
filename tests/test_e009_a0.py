"""External-log acceptance and diagnostics at the two separate E008 CLI boundaries."""

from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path("experiments/E009-A0").resolve()))
from siblings import BAD, GOOD, TABLES, config, observe, source


@pytest.fixture(scope="module")
def originals(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("runs")
    return {v: source(tmp / v, v) for v in dict.fromkeys((GOOD | BAD).values())}


def test_minimal_controls(originals):
    normal, gap = (json.loads(config(v)) for v in ("normal", "gap"))
    normal["cases"][0]["requests"][1].update(drafts={}, scores={})
    assert gap == normal
    for variant, n, cost in (("normal", 4, 10), ("gap", 1, 2)):
        _, out = originals[variant]
        trace = list(map(json.loads, (out / "events.jsonl").read_bytes().splitlines()))
        sd = [r for r in trace if r["case_id"] == "verify-f-global-B6"]
        jobs = [r for r in sd if r["event"] == "start"]
        assert len(jobs) == n and sum(r["duration_us"] for r in jobs) == cost == sd[-1]["t_us"]
        assert [(r["seq"], r["path"]) for r in sd if r["event"] == "pending" and r["request_id"] == "A"] == [
            (15, "a"), (16, "x")
        ]
        retire = [r["seq"] for r in sd if r["event"] == "retire" and r["request_id"] == "A"]
        assert retire == ([47, 48] if variant == "normal" else [20, 21])
        if variant == "normal":
            selection, = [e for e in sd if e["event"] == "select"]
            assert [x["path"] for x in selection["picks"]] == ["c", "a", "x"]
            assert (selection["rows"], selection["idle"]) == (5, 1)
            assert [(e["t_us"], e["prefix"]) for e in sd if e["event"] == "commit"] == [(10, "ab"), (10, "cd")]
        else:
            assert not any(e["event"] in {"prepared", "select", "commit"} for e in sd)
            discard, = [e for e in sd if e["event"] == "discard"]
            assert discard["selected"] == [e["node_id"] for e in sd if e["event"] == "pending"]


@pytest.mark.parametrize("name", GOOD)
def test_independent_callbacks(name, originals):
    row = observe(name, *originals[GOOD[name]])
    assert bool(row["moved"]) == (not name.startswith("unchanged"))
    assert row["audit"] == row["replay"] == "ok", row
    assert row["equal"] == TABLES


@pytest.mark.parametrize("name", BAD)
def test_invalid_callback(name, originals):
    row = observe(name, *originals[BAD[name]])
    a = row["anchor"]
    for reason in (row["audit"], row["replay"]):
        assert reason != "ok" and row["case"] in reason and "seq" in reason
    reason = row["audit"]
    assert "step 0 request None work None scenario" not in reason, reason
    if "missing" in name or "duplicate" in name or name == "same_id_other_pool":
        kind = "pending" if "pending" in name else "retire"
        # At a missing callback the real barrier may be a different member or the next step.
        assert f"seq {a['seq']} " in reason and a["event"] in reason, reason
        assert "request 'A'" in reason and "1.A.D" in reason and kind in reason, reason
        assert ("missing" if "missing" in name else "duplicate") in reason, reason
        assert ("1.A.D/x" if "missing" in name else "1.A.D/a") in reason, reason
    elif name in {"pending_path", "retire_path", "stale_round", "pending_producer", "retire_producer",
                  "pending_other_request", "retire_other_request", "wrong_work"}:
        assert f"seq {a['seq']} step {a['step']} " in reason and repr(a["request_id"]) in reason, reason
