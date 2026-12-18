"""E003-R1: zero work still produces one request per strategy."""

import csv
import hashlib
import json
from pathlib import Path

import pytest

from e003_r1_cases import zero_input
from specsim.e003 import run


def test_zero_only_export(tmp_path):
    config = zero_input(tmp_path / "zero.json")
    out = tmp_path / "out"
    run(config, out)

    with Path("results/E003/windows.csv").open("rb") as archive:
        assert (out / "windows.csv").read_bytes() == archive.readline()
    with (out / "requests.csv").open() as source:
        requests = list(csv.DictReader(source))
    modes = ("AR", "SD", "PEARL")
    assert [r["strategy"] for r in requests] == list(modes)
    for row in requests:
        assert row["case_id"] == "zero-" + row["strategy"]
        assert row["stop_reason"] == "limit"
        assert row["output"] == row["last_commit_us"] == ""
        for key in ("limit", "output_tokens", "draft_calls", "verify_calls", "draft_busy_us",
                    "verify_busy_us", "overlap_us", "stop_us", "drain_us"):
            assert row[key] == "0"

    events = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
    assert [(e["case_id"], e["seq"], e["event"], e["t_us"], e["prefix"]) for e in events] == [
        ("zero-" + mode, seq, kind, 0, "")
        for mode in modes for seq, kind in enumerate(("request", "stop"), 1)]
    assert all(e["reason"] == "limit" for e in events if e["event"] == "stop")

    manifest = json.loads((out / "manifest.json").read_text())
    assert (manifest["runs"], manifest["events"], manifest["windows"]) == (3, 6, 0)
    assert manifest["input_sha256"] == hashlib.sha256(config.read_bytes()).hexdigest()
    assert manifest["sha256"] == {
        name: hashlib.sha256((out / name).read_bytes()).hexdigest()
        for name in ("events.jsonl", "requests.csv", "windows.csv")}


def test_no_requests_is_an_error(tmp_path):
    config = zero_input(tmp_path / "empty.json", empty=True)
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="request|trial"):
        run(config, out)
    assert not out.exists()
