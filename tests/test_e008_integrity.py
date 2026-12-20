"""Sealed event rows must be independently meaningful, even with unchanged CSV projections."""

import json
import pytest
from test_e008_delivery import audit, example, seal


@pytest.mark.parametrize(
    "kind,column,wrong",
    [
        ("scenario", "future", 42),
        ("arrival", "private_target", "fake"),
        ("enqueue", "t_us", 1),
        ("admit", "balance", 999),
        ("pending", "score", 0),
        ("commit", "reason", "ghost"),
        ("complete", "t_us", 1),
        ("release", "resource", "ghost"),
        ("stop", "members", []),
        ("returned", "recipients", []),
        ("draft_read", "status", "ghost"),
        ("accept", "token", "?"),
    ],
)
def test_sealed_raw_event(tmp_path, kind, column, wrong):
    cfg, out = example(tmp_path)
    path = out / "events.jsonl"
    items = [json.loads(line) for line in path.read_bytes().splitlines()]
    row = next(e for e in items if e["event"] == kind)
    assert row.get(column) != wrong
    row[column] = wrong
    path.write_text("".join(json.dumps(e) + "\n" for e in items))
    seal(out)
    with pytest.raises(ValueError):
        audit(cfg, out)
