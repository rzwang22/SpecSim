"""Pin input provenance even for coherent alternative simulation results."""
import json
from pathlib import Path
from runpy import run_path

import pytest

from specsim.e005 import run

CONFIG = Path("experiments/E005/cases.json")


def test_source_check_and_digest(tmp_path):
    check = run_path("experiments/E005/check.py")["check"]
    out = tmp_path / "run"
    config = tmp_path / "source.json"
    first = json.loads(CONFIG.read_bytes())["cases"][:1]
    config.write_text(json.dumps({"cases": first}))
    run(config, out)
    check(config, out)
    with (out / "steps.csv").open("a") as table:
        table.write("\n")
    with pytest.raises(ValueError, match="digest"):
        check(config, out)


def test_coordinated_valid_alternative_is_not_the_specified_input(tmp_path):
    check = run_path("experiments/E005/check.py")["check"]
    first = json.loads(CONFIG.read_bytes())["cases"][:1]
    config = tmp_path / "source.json"
    config.write_text(json.dumps({"cases": first}))
    first[0]["requests"][0]["scores"][""][0][1] += 1
    other, out = tmp_path / "altered.json", tmp_path / "run"
    other.write_text(json.dumps({"cases": first}))
    run(other, out)
    check(other, out)
    from hashlib import sha256
    path = out / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["input_sha256"] = sha256(config.read_bytes()).hexdigest()
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="publication"):
        check(config, out)
