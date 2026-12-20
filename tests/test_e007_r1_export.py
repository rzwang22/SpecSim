"""The default analysis command publishes one complete set of UTF-8 tables."""
import csv
import json
import os
from pathlib import Path

import pytest

import experiments.E007.contrast as export
from experiments.E007.check import check
from experiments.E007.eligibility import compare
from specsim.e007 import run

NAMES = ("contrasts", "quotes", "members", "pairs", "counts")
QUOTES = "case_id step select_us n B clipped k L P H idle numerator V_us fallback penalty_us step_us chosen work_id"


def sample(name="main", policies=None):
    case = next(c for c in json.loads(Path("experiments/E007/cases.json").read_bytes())["cases"]
                if c["id"] == name)
    if name == "main":
        case["models"] = [m for m in case["models"] if m["id"] == "bucket2"]
    if policies is not None:
        case["policies"] = policies
    return case


def prepare(tmp, *cases):
    config, out = tmp / "cfg", tmp / "output"
    config.write_text(json.dumps(dict(cases=cases), ensure_ascii=False), encoding="utf-8")
    run(config, out)
    check(config, out)
    return config, out


def rows(out, name):
    with (out / (name+".csv")).open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if name == "quotes":
            assert reader.fieldnames == QUOTES.split()
        return list(reader)


@pytest.mark.parametrize("name,state,n", [
    ("zero", "zero", 0), ("empty", "zero", 0), ("missing", "gap", 0),
    ("emptytree", "complete", 2), ("target", "gap", 6)])
def test_standalone(tmp_path, name, state, n):
    cfg, out = prepare(tmp_path, sample(name))
    export.contrast(cfg, out)
    assert len(rows(out, "quotes")) == n
    wide, = rows(out, "contrasts")
    assert wide["status"] == state
    if state != "complete":
        assert wide["vs_ar_us"] == wide["vs_trim_us"] == ""
    assert len(rows(out, "members")) == 6


def test_priced_subset_round_trips_and_unconfigured_values_are_absent(tmp_path):
    c = sample(policies=["trim", "efficiency"])
    c["id"] = '场,\r"\n景'
    c["models"][0]["id"] = '桶\n"\r二'
    cfg, out = prepare(tmp_path, c)
    export.contrast(cfg, out)
    wide, = rows(out, "contrasts")
    assert wide["group"] == c["id"] and wide["model"] == c["models"][0]["id"]
    assert [wide[k] for k in ("trim_us", "efficiency_us", "ar_us", "vs_trim_us", "vs_ar_us")] == [
        "19", "18", "15", "-1", "3"]
    assert wide["round_robin_us"] == wide["trim_vs_global_us"] == ""
    assert {r["case_id"] for r in rows(out, "quotes")} == {
        m["case_id"] for m in rows(out, "members") if m["policy"] != "ar_single"}
    assert len(rows(out, "pairs")) == 3
    assert {r["total"] for r in rows(out, "counts") if r["scope"] == "common"} == {"0"}


def test_single_sd_has_control_but_no_priced_values(tmp_path):
    cfg, out = prepare(tmp_path, sample(policies=["global"]))
    export.contrast(cfg, out)
    wide, = rows(out, "contrasts")
    assert wide["case_id"] == "main-bucket2-global-B6" and wide["status"] == "complete"
    assert all(not wide[k] for k in ("declined", "clipped", "mean_completion_us", "latest_stop_us",
                                     "drain_us", "efficiency_us", "vs_ar_us"))
    assert not rows(out, "quotes")
    pair, = rows(out, "pairs")
    assert pair["policy"] == "global" and pair["delta_us"] == "4"
    # A one-member calculation cannot manufacture a reference.
    summary = {r["case_id"]: r for r in rows(out, "summary")}
    state, members, pairs = compare({}, {"global": wide["case_id"]}, summary)
    assert state == "complete" and members["global"]["rank"] == 1 and not pairs


def test_order_does_not_change_schema_or_case_binding(tmp_path):
    a, b, c = sample(), sample(), sample(policies=["progress", "trim"])
    b["id"], c["id"] = "reversed", "other"
    b["policies"].reverse()
    cfg, out = prepare(tmp_path, a, b, c)
    export.contrast(cfg, out)
    x, y, z = rows(out, "contrasts")
    for key in x.keys() - {"case_id", "group", "control_id", "ar_duplicate_of"}:
        assert x[key] == y[key]
    assert y["ar_duplicate_of"] == z["ar_duplicate_of"] == x["control_id"]
    assert z["global_us"] == z["vs_trim_us"] == "" and z["trim_us"] == "19"
    assert len(rows(out, "pairs")) == 16


def inventory(out):
    return {p.name: p.read_bytes() for p in out.iterdir()}


@pytest.mark.parametrize("collision", ("quotes", "counts"))
def test_existing_target_is_never_overwritten(tmp_path, collision):
    cfg, out = prepare(tmp_path, sample())
    (out / (collision+".csv")).write_bytes(b"untouched")
    before = inventory(out)
    with pytest.raises(FileExistsError):
        export.contrast(cfg, out)
    assert inventory(out) == before


@pytest.mark.parametrize("failure", ["write", "publish", "race"])
def test_interrupted_export_leaves_only_prior_files_then_retries(tmp_path, monkeypatch, failure):
    cfg, out = prepare(tmp_path, sample())
    before = inventory(out)
    target, method = (export, "write") if failure == "write" else (os, "link")
    real = getattr(target, method)
    called = []

    def interrupt(src, dst):
        called.append(src)
        if len(called) == 2:
            if failure == "race":
                Path(dst).write_bytes(b"concurrent")
            else:
                raise OSError("interrupted")
        real(src, dst)

    with monkeypatch.context() as patch:
        patch.setattr(target, method, interrupt)
        with pytest.raises(OSError):
            export.contrast(cfg, out)
    assert len(called) == 2
    if failure == "race":
        assert (out / "quotes.csv").read_bytes() == b"concurrent"
        (out / "quotes.csv").unlink()
    assert inventory(out) == before
    export.contrast(cfg, out)
    assert set(inventory(out)) - set(before) == {k+".csv" for k in NAMES}


def test_missing_quote_field_caught_before_any_write(tmp_path, monkeypatch):
    cfg, out = prepare(tmp_path, sample())
    real = export.price_rows

    def broken(events):
        for r in real(events):
            del r["step_us"]
            yield r

    before = inventory(out)
    monkeypatch.setattr(export, "price_rows", broken)
    monkeypatch.setattr(export, "write", lambda *a: pytest.fail("wrote before validation"))
    with pytest.raises(ValueError, match="quotes.*step_us"):
        export.contrast(cfg, out)
    assert inventory(out) == before
