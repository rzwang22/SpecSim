"""Prespecified contrasts, observed from actual event and process logs."""
from collections import defaultdict
import json
from pathlib import Path

import pytest

from e006_probe import b1
from specsim.batch_stats import replay

CONFIG = Path("experiments/E006/cases.json")


def logs(path):
    rows = defaultdict(list)
    for line in path.read_text().splitlines():
        record = json.loads(line)
        rows[record.pop("case_id")].append(record)
    return dict(rows)


@pytest.fixture(scope="module")
def matrix(tmp_path_factory):
    from specsim.e006 import run
    out = tmp_path_factory.mktemp("c") / "run"
    run(CONFIG, out)
    events = logs(out / "events.jsonl")
    assert len(events) == 92
    return events, logs(out / "registrations.jsonl"), json.loads((out / "effective.json").read_bytes())


def history(matrix, key):
    return matrix[0][key]


def ledger(matrix, key):
    return replay([dict(e, case_id=key) for e in history(matrix, key)])


def first(rows, kind, stage=None):
    return next(e for e in rows if e["event"] == kind and (stage is None or stage == e["stage"]))


def test_effective(matrix):
    effective = matrix[2]
    assert (effective["version"], effective["unit"]) == (1, "us")
    main = effective["cases"][0]
    assert main["requests"] == [dict(r, prompt="") for r in b1()["requests"]]
    assert (main["d"], main["x"], main["y"]) == (2, 0, 0)
    assert main["models"][-1] == dict(id="bucket", kind="bucket", buckets=[1, 2, 4, 8],
                                     a=1, b=2, fallback_us=3, unit="us", version=1)


@pytest.mark.parametrize("variant,logical,padded,calls,finish", [
    ("ar_single", [2]*4, [2]*4, (0, 4), (20, 20, 20)),
    ("round_robin-B2", [2]*4, [2]*4, (4, 4), (28, 28, 28)),
    ("round_robin-B4", [4, 2, 2], [4, 2, 2], (3, 3), (21, 25, 25)),
    ("round_robin-B6", [6, 2], [8, 2], (2, 2), (14, 22, 26)),
    ("global-B6", [6, 1, 1], [8, 1, 1], (3, 3), (21, 25, 29)),
    ("progress-B6", [6, 1, 1], [8, 1, 1], (3, 3), (21, 25, 29)),
])
def test_matrix(matrix, variant, logical, padded, calls, finish):
    previous = None
    for model, end in zip(("fixed", "exact", "bucket"), finish, strict=True):
        key = f"main-{model}-{variant}"
        ev = history(matrix, key)
        _, _, rows, total = ledger(matrix, key)
        assert (total["D_calls"], total["V_calls"]) == calls
        assert total["drain_us"] == end and total["rows"] == 8
        assert [r["output"] for r in rows] == ["abcd", "uvwx"]
        shape = [e["execution"] for e in ev if e["event"] == "start" and e["stage"] == "V"]
        assert [s["L"] for s in shape] == logical
        assert [s["P"] for s in shape] == (padded if model == "bucket" else logical)
        semantic = [dict(e, t_us=0) for e in ev if e["event"] in
                    ("select", "draft_read", "commit", "accept", "retire", "target_read")]
        assert previous is None or semantic == previous
        previous = semantic


@pytest.mark.parametrize("rate,b6,b4", [
    ("b1", 16, 17), ("b2", 26, 25), ("b3", 36, 33), ("with6", 22, 25), ("max4", 25, 25),
])
def test_slope_and_fallback(matrix, rate, b6, b4):
    key = f"sweep-{rate}-round_robin-B"
    assert [ledger(matrix, key + b)[3]["drain_us"] for b in ("6", "4")] == [b6, b4]
    shape = first(history(matrix, key+"6"), "start", "V")["execution"]
    assert shape["fallback"] == (rate == "max4")
    if rate.startswith("b"):
        assert b6-b4 == 2*int(rate[1:])-3


@pytest.mark.parametrize("policy,stops,rows", [
    ("round_robin", [30, 30], [2, 2]), ("global", [19, 30], [3]), ("progress", [30, 19], [3]),
])
def test_nonempty_public_suffix(matrix, policy, stops, rows):
    name = f"rich-bucket-{policy}-B6"
    ev = history(matrix, name)
    second = [e for e in ev if e["step"] == 2]
    assert first(second, "start", "V")["execution"]["member_rows"] == rows
    assert [r["stop_us"] for r in ledger(matrix, name)[2]] == stops
    assert first(ev, "select") == first(history(matrix, f"main-bucket-{policy}-B6"), "select")
    assert all(e["nodes"] for e in second if e["event"] == "draft_read")


@pytest.mark.parametrize("policy", ["round_robin", "global", "progress"])
def test_first_private_difference_and_real_clock(matrix, policy):
    for model, t in (("fixed", 7), ("exact", 15), ("bucket", 19)):
        suffix = f"-{model}-{policy}-B6"
        a, b = [history(matrix, label + suffix) for label in ("main", "hidden")]
        x, y = next((x, y) for x, y in zip(a, b) if x != y)
        assert (x["event"], x["t_us"], x["offset"], x["token"]) == ("target_read", t, 1, "b")
        assert y == dict(x, token="x")
        assert first(b, "commit")["prefix"] == "ax"
        assert next(e for e in b if e["event"] == "draft_read" and e["step"] == 2
                    and e["request_id"] == "R")["snapshot"]["prefix"] == "ax"
        assert matrix[1]["main"+suffix][2]["t_us"] == t


def test_communication_and_gaps(matrix):
    _, _, rows, total = ledger(matrix, "replace-bucket-progress-B4")
    assert rows[2]["admit_us"] == rows[2]["wait_us"] == 13
    assert (total["drain_us"], total["X_busy_us"], total["Y_busy_us"]) == (26, 2, 2)
    assert ledger(matrix, "replace-bucket-ar_single")[3]["drain_us"] == 18
    ev = history(matrix, "idle-bucket-round_robin-B8")
    assert first(ev, "select")["idle"] == 4 and first(ev, "start", "V")["execution"]["H"] == 0
    for label, b, gap in [("target", 3, 1), ("missing", 4, 0), ("partial", 4, 5)]:
        _, _, requests, total = ledger(matrix, f"{label}-bucket-global-B{b}")
        assert not total["covered"] and requests[0]["gap_offset"] == gap


@pytest.mark.parametrize("field,value", [
    ("models", []), ("models", [dict(kind="exact", id="x", extra=1)]),
    ("models", [dict(kind="bucket", id="x", buckets=[1, True])]),
    ("models", [dict(kind="exact", id="x")]*2), ("budgets", [2, 2]), ("budgets", [False]),
    ("budgets", []), ("budgets", [1]), ("policies", ["ar_single"]), ("v_us", 7),
])
def test_e006_last_case_must_pass_before_any_trial(field, value, monkeypatch, tmp_path):
    from specsim.e006 import run
    from specsim.engine import Engine
    monkeypatch.setattr(Engine, "run", lambda *_: pytest.fail("partial execution"))
    raw = json.loads(CONFIG.read_text())
    raw["cases"][1][field] = value
    config = tmp_path / "bad.json"
    config.write_text(json.dumps(raw))
    with pytest.raises(ValueError) as exc:
        run(config, tmp_path / "out")
    assert f"cases[1].{field}" in str(exc.value)
