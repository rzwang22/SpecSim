"""C follow-up: archive-compatible records and repeated AR controls."""
import csv
import json
from pathlib import Path


from experiments.E007.contrast import contrast, write
from specsim.e007 import run


def test_record_ending_is_lf_even_with_quoted_cr(tmp_path):
    path = tmp_path / "out.csv"
    write(path, [dict(a="r\rx", b="q\nx")])
    assert path.read_bytes() == b'a,b\n"r\rx","q\nx"\n'


def test_joint_control_report(tmp_path):
    config = json.loads(Path("experiments/E007/cases.json").read_bytes())
    config["cases"] = config["cases"][:2]
    for c in config["cases"]:
        c["models"] = c["models"][:2]
        c["budgets"] = [4, 6]
    cfg, out = tmp_path / "input", tmp_path / "output"
    cfg.write_text(json.dumps(config), encoding="utf-8")
    run(cfg, out)
    contrast(cfg, out)
    with (out / "contrasts.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["ar_reused"] for r in rows] == ["False", "True"] * 4
    assert [r["ar_duplicate_of"] for r in rows] == [
        "", "", "", "", "main-exact1-ar_single", "main-exact1-ar_single",
        "main-exact2-ar_single", "main-exact2-ar_single"]
    for name in ("contrasts", "quotes"):
        assert b"\r" not in (out / f"{name}.csv").read_bytes()
