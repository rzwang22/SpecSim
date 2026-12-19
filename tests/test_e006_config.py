import csv
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path

import pytest

from e006_probe import b1, samples
from specsim.e005 import run
from specsim.engine import Engine

check = run_path("experiments/E005/check.py")["check"]


@pytest.mark.parametrize("name,key", [("mode", "mode"), ("shared", "shared"), ("v_us", "v_us"),
                                       ("duplicate", "batch_budget")])
def test_reject_silent_controls_even_with_updated_manifest(tmp_path, name, key):
    config, output = tmp_path / "input", tmp_path / "out"
    config.write_text(dict(samples())["control"])
    run(config, output)
    config.write_text(dict(samples())[name])
    path = output / "manifest.json"
    meta = json.loads(path.read_text())
    path.write_text(json.dumps(dict(meta, input_sha256=sha256(config.read_bytes()).hexdigest())))
    with pytest.raises(ValueError, match=key):
        check(config, output)
    with pytest.raises(ValueError, match=key):
        run(config, tmp_path / "other")


def invalid():
    for kind, key, value in [
        ("root", "mode", "single"), ("root", "cases", {}),
        ("case", "d", False), ("case", "v", 5.0), ("case", "x", -1), ("case", "y", None),
        ("case", "id", "B1"), ("case", "batch_budget", True), ("case", "batch_budget", 1),
        ("case", "m", 0), ("case", "requests", {}), ("case", "policies", []),
        ("case", "policies", ["global", "global"]), ("case", "policies", ["ar"]),
        ("case", "policies", "global"), ("case", "policies", [False]),
        ("request", "private_target", 1), ("request", "capacity", 1.0), ("request", "limit", False),
        ("request", "id", "S"), ("request", "method", "ar"), ("request", "budget", 0),
        ("request", "goal", 0.0), ("request", "phase_cap", False), ("request", "depth", None),
        ("request", "prompt", []), ("request", "scores", []), ("request", "drafts", True),
        ("request", "cap", 3),
    ]:
        case = b1() | {"id": "second"}
        root = {"cases": [b1(), case]}
        where, obj = {"root": ("", root), "case": ("cases[1]", case),
                      "request": ("cases[1].requests[0]", case["requests"][0])}[kind]
        obj[key] = value
        yield json.dumps(root), where, key
    for old, new, key in [
        ('"cases":', '"cases":[],"cases":', "cases"),
        ('"limit":', '"limit":1,"limit":', "limit"),
        ('"a": []', '"a": [], "a":[]', "a"),
        ('"scores": {"":', '"scores":{"":[],"":', "scores"),
        ('"a", 900', '"a", true', "scores"),
    ]:
        raw = dict(samples())["control"]
        assert old in raw
        yield raw.replace(old, new, 1), "", key


@pytest.mark.parametrize("raw,where,key", [pytest.param(*r, id=f"{i}-{r[-1]}")
                                           for i, r in enumerate(invalid())])
def test_full_preflight_before_first_clock(monkeypatch, tmp_path, raw, where, key):
    config = tmp_path / "config"
    config.write_text(raw)
    monkeypatch.setattr(Engine, "run", lambda *_: pytest.fail("preflight was late"))
    with pytest.raises(ValueError) as exc:
        run(config, tmp_path / "out")
    assert where in str(exc.value) and key in str(exc.value)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("kind", ["v", "empty", "zero", "miss", "gap", "default"])
def test_valid_controls_and_data_keys(kind, tmp_path):
    case = b1()
    if kind == "v":
        case["v"] = 50
    else:
        request = dict(id="R", limit=1, private_target="a")
        case = dict(id="small", policies=["global"], requests=[request], batch_budget=1)
        if kind == "empty":
            case.update(requests=[], batch_budget=0)
        elif kind == "zero":
            request["limit"] = case["batch_budget"] = 0
        elif kind == "miss":
            request.update(method="tree", drafts={"": [], "mode": [], "v_us": []})
        elif kind == "default":
            request.update(drafts={"": "a"}, scores={"": [["a", 700]]})
    config, out = tmp_path / "config", tmp_path / "out"
    config.write_text(json.dumps({"cases": [case]}))
    run(config, out)
    check(config, out)
    with (out / "summary.csv").open() as f:
        rows = list(csv.DictReader(f))
    if kind == "v":
        assert [int(r["drain_us"]) for r in rows] == [104, 156, 156, 400]
    else:
        assert rows[0]["covered"] == str(kind != "gap")
        assert int(rows[0]["drain_us"]) == {"empty": 0, "zero": 0, "miss": 7,
                                           "gap": 2, "default": 7}[kind]
