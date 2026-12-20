"""A0. A common projection error survives run/replay byte checks and valid hashes."""
import csv
from hashlib import sha256
import json
from pathlib import Path

import pytest

from experiments.E006.check import check
from specsim import e006

TRIAL = "main-max4-global-B6"


@pytest.fixture
def inputs(tmp_path):
    # E005 B1. D=2, X=1, Y=2. First V costs 1+2*6+3=16 and commits
    # abcd / uv at 21. Then S alone uses two one-row V, for a total of 37.
    case = json.loads(Path("experiments/E006/cases.json").read_bytes())["cases"][0]
    case.update(policies=["global"], budgets=[6], x=1, y=2,
                models=[dict(kind="bucket", id="max4", buckets=[1, 2, 4])])
    path = tmp_path / "input.json"
    path.write_text(json.dumps(dict(cases=[case])), encoding="utf-8")
    return path, tmp_path / "run", tmp_path / "replay"


@pytest.mark.parametrize("table,column,value", [
    ("works", "V_base_us", 2),
    ("works", "V_rows_us", 11),
    ("works", "V_penalty_us", 0),
    ("works", "V_padding_us", 2),
    ("works", "V_method", "bucket"),
    ("works", "rows", 5),
    ("works", "inputs", "[]"),
    ("steps", "V_penalty_us", 6),
    ("steps", "V_rows_us", 13),
    ("steps", "member_rows", "[2,4]"),
    ("steps", "accepted", 3),
    ("steps", "increments", "{}"),
    ("steps", "verification", "2.A.V"),
    ("allocations", "rows", 3),
    ("allocations", "selected", "[]"),
    ("allocations", "producer", "2.A.D"),
    ("allocations", "final_left", 100),
    ("allocations", "matched", "[]"),
    ("candidates", "retirement", "round_closed"),
    ("candidates", "selected", 0),
    ("candidates", "accepted", 0),
    ("candidates", "pick_order", 2),
    ("requests", "accepted", 0),
    ("requests", "output", "abc"),
    ("summary", "V_fallbacks", 0),
    ("summary", "accepted", 3),
    ("summary", "score", 3001),
    ("summary", "tokens_per_s", 216216),
])
def test_common_wrong_projection(inputs, monkeypatch, table, column, value):
    config, out, replay = inputs
    project = e006.tables

    def erroneous(events):
        data = project(events)
        row = next(r for r in data[table] if r["case_id"] == TRIAL and r.get("stage", "V") == "V")
        assert row[column] != value
        row[column] = value
        return data

    monkeypatch.setattr(e006, "tables", erroneous)
    e006.run(config, out)
    e006.rebuild(out / "events.jsonl", replay)
    files = list(replay.glob("*.csv"))
    assert len(files) == 6
    for path in files:
        assert path.read_bytes() == (out / path.name).read_bytes()
    with pytest.raises(ValueError) as exc:
        check(config, out)
    assert all(part in str(exc.value) for part in (table, TRIAL, column)), str(exc.value)


@pytest.mark.parametrize("issue", [
    "header", "duplicate_header", "extra_cell", "missing_cell", "duplicate_row",
    "missing_row", "orphan_case", "renamed_node", "unit",
])
def test_schema_and_integrity(inputs, issue):
    config, out, _ = inputs
    e006.run(config, out)
    check(config, out)
    path = out / "candidates.csv"
    manifest = out / "manifest.json"
    meta = json.loads(manifest.read_bytes())
    with path.open(encoding="utf-8", newline="") as f:
        header, *rows = csv.reader(f)
    if issue == "header":
        header[-1] = "retired_ns"
    elif issue == "duplicate_header":
        header[-1] = header[-2]
    elif issue == "extra_cell":
        rows[0].append("")
    elif issue == "missing_cell":
        rows[0].pop()
    elif issue == "duplicate_row":
        rows.append(rows[0])
    elif issue == "missing_row":
        rows.pop()
    elif issue == "orphan_case":
        rows.append(["foreign", *rows[0][1:]])
    elif issue == "renamed_node":
        rows[0][header.index("node_id")] = "1.A.D/wrong"
    else:
        meta["time_unit"] = "ms"
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([header, *rows])
    meta["counts"]["candidates"] = len(rows)
    meta["sha256"][path.name] = sha256(path.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="unit" if issue == "unit" else "candidates"):
        check(config, out)
