"""CSV evidence must be derivable from raw events alone."""
import csv
from hashlib import sha256
import json
from pathlib import Path

import pytest

CONFIG = Path("experiments/E005/cases.json")
TABLES = ["works", "steps", "requests", "summary", "allocations", "candidates"]


def read(out, table, name="B3-global"):
    with (out / f"{table}.csv").open() as f:
        return [r for r in csv.DictReader(f) if r["case_id"] == name]


def test_rebuild_from_log_only(tmp_path, monkeypatch):
    from specsim import e005
    from specsim.engine import Engine

    out, copy = tmp_path / "run", tmp_path / "audit"
    e005.run(CONFIG, out)
    manifest = json.loads((out / "manifest.json").read_bytes())
    assert manifest["trials"] == 66 and manifest["source"] == "synthetic"
    assert manifest["input_sha256"] == sha256(CONFIG.read_bytes()).hexdigest()
    assert len(manifest["sha256"]) == 8
    for f, digest in manifest["sha256"].items():
        assert sha256((out / f).read_bytes()).hexdigest() == digest
    monkeypatch.setattr(Engine, "run", lambda *a: pytest.fail("audit re-executed simulation"))
    e005.rebuild(out / "events.jsonl", copy)
    for name in TABLES:
        assert (out / f"{name}.csv").read_bytes() == (copy / f"{name}.csv").read_bytes()
    one, two = read(out, "steps")
    assert [s["score"] for s in (one, two)] == ["3000", "3250"]
    assert [s["candidates"] for s in (one, two)] == ["8", "6"]
    assert [s["output_tokens"] for s in (one, two)] == ["6", "6"]
    total, = read(out, "summary")
    assert [int(total[k]) for k in ("selected", "accepted", "bonus", "idle", "score",
                                    "D_busy_us", "V_busy_us")] == [8, 8, 4, 0, 6250, 4, 10]
    allocation = read(out, "allocations")[2]
    assert [allocation[k] for k in ("request_id", "root", "rows", "delta", "reason",
                                    "extra", "accepted")] == ["R", "abcd", "2", "ef", "bonus", "f", "1"]
    node, = (r for r in read(out, "candidates") if r["path"] == "abcdef")
    assert (node["selected"], node["accepted"], node["retirement"]) == ("0", "0", "resolved")
    orphan, = read(out, "candidates", "B5-missing-global")
    assert orphan["retirement"] == "request_stopped" and orphan["selected"] == "0"
    assert not read(out, "allocations", "B5-missing-global")
    with pytest.raises(FileExistsError):
        e005.rebuild(out / "events.jsonl", copy)


def test_zero_limit_exports_with_headers(tmp_path):
    from specsim import e005

    spec = json.loads(CONFIG.read_text())["cases"][0]
    for r in spec["requests"]:
        r["limit"] = 0
    config = tmp_path / "zero.json"
    config.write_text(json.dumps(dict(cases=[spec])))
    out = tmp_path / "new"
    e005.run(config, out)
    for name in ("candidates", "allocations", "works", "steps"):
        assert len((out / f"{name}.csv").read_text().splitlines()) == 1
    assert read(out, "summary", "B1-ar")[0]["rows"] == "0"
