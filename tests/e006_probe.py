"""Run identical raw B1 JSON variants at either checkout, including duplicate keys."""
from contextlib import redirect_stdout
import csv
import io
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory

from specsim.e005 import run


def b1():
    return json.loads(Path("experiments/E005/cases.json").read_bytes())["cases"][0]


def samples():
    case = b1()
    for name, extra in [("control", {}), ("mode", {"mode": "dual"}), ("shared", {"shared": True}),
                        ("v_us", {"v_us": 50}), ("v", {"v": 50})]:
        yield name, json.dumps({"cases": [case | extra]})
    yield "duplicate", json.dumps({"cases": [case]}).replace(
        '"batch_budget": 6', '"batch_budget": 4, "batch_budget": 6')


if __name__ == "__main__":
    check = run_path("experiments/E005/check.py")["check"]
    for name, content in samples():
        with TemporaryDirectory() as tmp:
            config, output = Path(tmp) / "input.json", Path(tmp) / "out"
            config.write_text(content)
            row = {"variant": name}
            with redirect_stdout(io.StringIO()):
                try:
                    run(config, output)
                except ValueError as exc:
                    row["rejected"] = str(exc)
                else:
                    with (output / "summary.csv").open() as f:
                        row["drain_us"] = [int(s["drain_us"]) for s in csv.DictReader(f)]
                    try:
                        check(config, output)
                    except ValueError as exc:
                        row["audit"] = str(exc)
                    else:
                        row["audit"] = "accepted"
            print(json.dumps(row, sort_keys=True))
