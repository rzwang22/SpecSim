"""Round trip serialized ledgers and compare complete replays with plain AR."""
import csv
from itertools import groupby
import json
from pathlib import Path

import pytest

from specsim.e035 import run, simulate
from specsim.pool_stats import replay


CONFIG = Path("experiments/E003.5/cases.json")


def test_explicit_selection_cannot_name_a_missing_node_on_miss():
    events = []
    with pytest.raises(ValueError, match="unknown"):
        simulate(method="ngram", prompt="pq", limit=1, target="r",
                 selection={"": ["r"]}, events=events)
    assert [e["stage"] for e in events if e["event"] == "start"] == ["D"]


def test_formal_round_trip_and_ar(tmp_path):
    directory = tmp_path / "all"
    run(CONFIG, directory)
    cases = {case["id"]: case for case in json.loads(CONFIG.read_text())["cases"]}
    events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
    by_id = {key: list(group) for key, group in groupby(events, lambda e: e["case_id"])}
    assert set(by_id) == cases.keys()
    ledgers = {k: [] for k in ("works", "nodes", "rounds", "requests")}
    for case_id, case in cases.items():
        w, n, r, total = replay(by_id[case_id])
        limit, target = case["limit"], case["private_target"]
        ar = simulate(method="ar", limit=limit, target=target)
        if total["stop_reason"] == "draft_uncovered":
            assert ar[-1]["prefix"].startswith(total["output"])
        else:
            assert total["output"] == ar[-1]["prefix"]
            assert total["stop_reason"] == ar[-1]["reason"]
        assert total["drain_us"] == sum(x["duration_us"] for x in w)
        assert total["accepted"] == sum(x["status"] == "accepted" for x in n)
        total.update(method=case["method"], limit=limit, rounds=len(r))
        for ledger, rows in zip(ledgers.values(), (w, n, r, [total]), strict=True):
            ledger.extend(rows)
    for name, rows in ledgers.items():
        with (directory / (name + ".csv")).open() as stream:
            assert list(csv.DictReader(stream)) == [
                {k: "" if v is None else str(v) for k, v in row.items()} for row in rows]
    with pytest.raises(FileExistsError):
        run(CONFIG, directory)


def test_zero_output_header_only(tmp_path):
    config = tmp_path / "zero.json"
    config.write_text(json.dumps({"cases": [dict(id="zero", method="ar", private_target="", limit=0)]}))
    out = tmp_path / "out"
    run(config, out)
    for table in ("nodes", "works", "rounds"):
        header, = (out / (table + ".csv")).read_text().splitlines()
        assert header.startswith("case_id,")
    assert len((out / "requests.csv").read_text().splitlines()) == 2


@pytest.mark.parametrize("field", ["capacity", "max_depth", "budget", "draft_us", "verify_us"])
@pytest.mark.parametrize("value", [0, -1, 1.5, True])
def test_invalid_public_parameter_fails_before_start(field, value):
    events = []
    with pytest.raises(ValueError):
        simulate(method="step", target="x", limit=1, events=events, **{field: value})
    assert events == []
