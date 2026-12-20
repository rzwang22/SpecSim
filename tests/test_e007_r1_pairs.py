"""Condition, member and matched-pair populations must not leak into each other."""
import csv
import json
from pathlib import Path

import pytest

from experiments.E007.contrast import contrast
from specsim.e007 import run

EDGE = Path("experiments/E007-R1/cases.json")
FORMAL = Path("experiments/E007/cases.json")


def read(out, name):
    with (out / (name + ".csv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def cases(tmp_path_factory):
    out = tmp_path_factory.mktemp("partial") / "data"
    run(EDGE, out)
    contrast(EDGE, out)
    return out


def test_irrelevant_gap_invalidates_ranking_only(cases):
    rows = {r["group"]: r for r in read(cases, "contrasts")}
    for group, failed, delta in (("rotation", "round_robin", "6"), ("priority", "progress", "-1")):
        r = rows[group]
        assert (r[failed+"_us"], r["status"], r["vs_trim_us"], r["vs_ar_us"]) == ("9", "gap", "0", delta)
    assert rows["priority"]["ar_duplicate_of"] == rows["rotation"]["control_id"]


def test_baseline_gap_preserves_the_ar_pair(cases):
    r = next(r for r in read(cases, "contrasts") if r["group"] == "partial")
    assert (r["status"], r["trim_us"], r["efficiency_us"], r["ar_us"]) == ("gap", "21", "22", "20")
    assert (r["vs_trim_us"], r["vs_ar_us"]) == ("", "2")


def test_incomplete_member_keeps_its_identity_and_cost(cases):
    members = read(cases, "members")
    summary = {s["case_id"]: s for s in read(cases, "summary")}
    assert len(members) == len(summary) == 18
    assert {m["case_id"] for m in members} == summary.keys()
    for m in members:
        assert m["rank"] == ""
        for k in "policy covered drain_us D_busy_us V_busy_us X_busy_us Y_busy_us".split():
            assert m[k] == summary[m["case_id"]][k]
    failed = next(m for m in members if m["case_id"] == "rotation-fixed-round_robin-B4")
    assert [failed[k] for k in ("covered", "status", "drain_us", "D_busy_us", "V_busy_us")] == [
        "False", "gap", "9", "4", "5"]


def test_each_pair_has_its_own_eligibility(cases):
    pairs = read(cases, "pairs")
    by_id = {(p["group"], p["policy"], p["reference"]): p for p in pairs}
    assert len(pairs) == len(by_id) == 21
    for group, who in (("rotation", "round_robin"), ("priority", "progress")):
        p = by_id[group, who, "ar_single"]
        assert (p["status"], p["reason"], p["delta_us"], p["speedup"]) == ("gap", "policy_gap", "", "")
    p = by_id["partial", "efficiency", "trim"]
    assert p["reason"] == "reference_gap" and p["speedup"] == p["delta_us"] == ""
    for group, elapsed, ar in [("rotation", 21, 15), ("priority", 14, 15), ("partial", 22, 20)]:
        p = by_id[group, "efficiency", "ar_single"]
        assert p["status"] == "complete" and not p["reason"]
        assert int(p["delta_us"]) == elapsed-ar and float(p["speedup"]) == ar/elapsed
    counts = {(r["scope"], r["policy"], r["reference"]): r for r in read(cases, "counts")}
    assert counts["common", "efficiency", "ar_single"]["valid"] == "0"
    assert counts["pair", "efficiency", "ar_single"]["valid"] == "3"
    assert counts["pair", "efficiency", "trim"]["valid"] == "2"


def test_original_populations_ar_gaps_and_ties(tmp_path):
    out = tmp_path / "run"
    run(FORMAL, out)
    contrast(FORMAL, out)
    wide = read(out, "contrasts")
    assert [sum(r["status"] == k for r in wide) for k in ("complete", "gap", "zero")] == [39, 2, 2]
    counts = {(r["scope"], r["policy"], r["reference"]): r for r in read(out, "counts")}
    for scope, ref, expected in [
        ("common", "trim", [39, 9, 20, 10]), ("pair", "ar_single", [39, 2, 7, 30]),
        ("declined", "ar_single", [21, 0, 0, 21]), ("declined", "trim", [21, 9, 2, 10]),
    ]:
        r = counts[scope, "efficiency", ref]
        assert [int(r[k]) for k in ("valid", "faster", "tied", "slower")] == expected
    members = read(out, "members")
    assert len(members) == 43*6
    assert {m["rank"] for m in members if m["group"] == "main" and m["model"] == "exact2"} == {"1"}
    assert {m["policy"]: m["rank"] for m in members if m["group"] == "main"
            and m["model"] == "bucket2"} == dict(ar_single="1", efficiency="2", round_robin="3",
                                                progress="3", trim="3", **{"global": "3"})
    pairs = read(out, "pairs")
    assert len(pairs) == 43*7
    for pair in pairs:
        if pair["group"] in ("zero", "empty", "target"):
            problem = "gap" if pair["group"] == "target" else "zero"
            assert pair["reason"] == f"policy_{problem}|reference_{problem}"
            assert not pair["speedup"] and not pair["delta_us"]
    assert sum(r["ar_reused"] == "True" for r in wide) == 6
    assert sum(bool(r["ar_duplicate_of"]) for r in wide) == 12


def test_cross_check_before_rankings(tmp_path):
    out = tmp_path / "out"
    run(EDGE, out)
    f = out / "comparisons.jsonl"
    data = [json.loads(line) for line in f.read_bytes().splitlines()]
    data[0]["control_id"] = data[-1]["control_id"]
    f.write_text("".join(json.dumps(v)+"\n" for v in data), encoding="utf-8")
    from hashlib import sha256
    p = out / "manifest.json"
    meta = json.loads(p.read_bytes())
    meta["sha256"][f.name] = sha256(f.read_bytes()).hexdigest()
    p.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="comparisons"):
        contrast(EDGE, out)
    assert not (out / "contrasts.csv").exists()
