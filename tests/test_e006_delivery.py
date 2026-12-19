import csv
from hashlib import sha256
import json
from pathlib import Path

import pytest

from specsim.e006 import run

CONFIG = Path("experiments/E006/cases.json")


def test_rebuilt_csv_and_pairings(tmp_path):
    from specsim.e006 import rebuild
    out, ledger = tmp_path / "out", tmp_path / "replayed"
    run(CONFIG, out)
    rebuild(out / "events.jsonl", ledger)
    assert len(list(ledger.glob("*.csv"))) == 6
    for table in ledger.glob("*.csv"):
        assert table.read_bytes() == (out / table.name).read_bytes()
    with (out / "summary.csv").open() as f:
        totals = {row["case_id"]: row for row in csv.DictReader(f)}
    assert len(totals) == 92
    t = totals["main-bucket-round_robin-B6"]
    assert [int(t[k]) for k in ("L", "P", "H", "V_base_us", "V_rows_us", "V_penalty_us",
                                "V_padding_us", "V_busy_us", "D_busy_us")] == [8, 10, 2, 2, 20, 0, 4, 22, 4]
    assert float(t["mean_completion_us"]) == 26
    assert float(totals["rich-bucket-progress-B6"]["mean_completion_us"]) == 24.5
    assert totals["target-bucket-global-B3"]["mean_completion_us"] == ""
    pairs = {row["case_id"]: row for row in map(json.loads, (out / "comparisons.jsonl").read_text().splitlines())}
    assert len(pairs) == 67
    assert pairs["main-bucket-round_robin-B6"]["speedup"] == 20/26
    for key, pair in pairs.items():
        if totals[key]["covered"] == "False" or totals[key]["drain_us"] == "0":
            assert pair["speedup"] is None
        else:
            assert pair["speedup"] == int(totals[pair["control_id"]]["drain_us"])/int(totals[key]["drain_us"])
    with pytest.raises(FileExistsError):
        rebuild(out / "events.jsonl", ledger)


def test_input_attestation_even_when_alternative_is_coherent(tmp_path):
    from experiments.E006.check import check
    root = json.loads(CONFIG.read_bytes())
    root["cases"] = root["cases"][:1]
    original = tmp_path / "original"
    original.write_text(json.dumps(root))
    root["cases"][0]["models"][-1]["b"] = 3
    different, out = tmp_path / "different", tmp_path / "out"
    different.write_text(json.dumps(root))
    run(different, out)
    check(different, out)
    path = out / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["input_sha256"] = sha256(original.read_bytes()).hexdigest()
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="effective"):
        check(original, out)
    with (out / "events.jsonl").open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="digest"):
        check(original, out)


def test_empty_trial_headers(tmp_path):
    out, cfg = tmp_path / "out", tmp_path / "cfg"
    c = json.loads(CONFIG.read_bytes())["cases"][-1]
    assert c["requests"] == []
    cfg.write_text(json.dumps(dict(cases=[c])))
    run(cfg, out)
    for file in ("steps", "works", "candidates", "allocations", "requests"):
        assert len((out / f"{file}.csv").read_text().splitlines()) == 1
