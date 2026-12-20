"""C. Keep the input reference outside both the simulation and the event-only projection."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

from specsim.e007 import run


CONFIG = Path("experiments/E007/cases.json")


def test_matrix_uses_no_production_selector_or_projection(tmp_path):
    out = tmp_path / "out"
    run(CONFIG, out)
    code = """
import sys
from pathlib import Path
from experiments.E007.check import check
check(Path(sys.argv[1]), Path(sys.argv[2]))
for name in ('engine', 'batches', 'policies', 'prefix', 'prefix_replay', 'selection', 'pricing',
             'budget_replay', 'shape_replay', 'shape_tables', 'budget_tables', 'batch_stats'):
    if 'specsim.' + name in sys.modules:
        raise AssertionError(name)
"""
    subprocess.run([sys.executable, "-S", "-c", code, CONFIG, out], check=True)


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def reseal(config, out):
    path = out / "manifest.json"
    meta = json.loads(path.read_bytes())
    meta["input_sha256"] = sha256(config.read_bytes()).hexdigest()
    meta["sha256"] = {p: sha256((out / p).read_bytes()).hexdigest() for p in meta["sha256"]}
    write(path, meta)


def fixture(group="main"):
    case = next(c for c in json.loads(CONFIG.read_bytes())["cases"] if c["id"] == group)
    case["models"] = [m for m in case["models"] if m["id"] == ("exact2" if group == "tie" else "bucket2")]
    case["policies"] = ["efficiency"]
    return dict(cases=[case])


@pytest.mark.parametrize("fault", ["score", "tariff", "nonoptimal", "tie"])
def test_coordinated_alternative_under_original_input(tmp_path, fault):
    root = fixture("tie" if fault == "tie" else "main")
    config, other, real, out = (tmp_path / p for p in ("config", "other", "real", "out"))
    write(config, root)
    run(config, real)
    case = root["cases"][0]
    if fault == "score":
        # Preserves the order and chosen k. All published nodes, quotes and tables agree.
        case["requests"][0]["scores"][""][1][1] = 851
    elif fault == "tariff":
        case["models"][0]["b"] = 3
    else:
        # Execute the legal longer prefix, then mislabel every record as the efficiency policy.
        case["policies"] = ["trim"]
    write(other, root)
    run(other, out)
    if case["policies"] == ["trim"]:
        for path in (*out.glob("*.csv"), *out.glob("*.jsonl")):
            path.write_bytes(path.read_bytes().replace(b"trim", b"efficiency"))
        path = out / "events.jsonl"
        events = [json.loads(line) for line in path.read_bytes().splitlines()]
        choice, = [e["analysis"] for e in events if e["event"] == "select"]
        values = [1000, 1400] if fault == "tie" else [2000, 2900, 3800, 4650, 5500]
        assert choice["chosen"] == len(values)-1
        for quote, numerator in zip(choice["quotes"], values, strict=True):
            quote["numerator"] = numerator
        path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    (out / "effective.json").write_bytes((real / "effective.json").read_bytes())
    reseal(config, out)
    from experiments.E007.check import check
    check(config, real)
    with pytest.raises(ValueError):
        check(config, out)


@pytest.mark.parametrize("fault", ["omission", "cost", "mass", "order", "future", "registered"])
def test_unexecuted_alternative_is_audited(tmp_path, fault):
    config, out = tmp_path / "config", tmp_path / "out"
    write(config, fixture())
    run(config, out)
    path = out / ("registrations.jsonl" if fault == "registered" else "events.jsonl")
    events = [json.loads(line) for line in path.read_bytes().splitlines()]
    if fault == "registered":
        events[-1]["t_us"] += 1
    else:
        analysis = next(e["analysis"] for e in events if e["event"] == "select")
        assert analysis["chosen"] == 2
        quotes = analysis["quotes"]
        if fault == "omission":
            quotes.pop()
        elif fault == "cost":
            quotes[-1].update(V_us=16, step_us=18)
        elif fault == "mass":
            quotes[-1]["numerator"] += 1
        elif fault == "order":
            analysis["order"].reverse()
        else:
            analysis["future"] = "abc"
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    reseal(config, out)
    from experiments.E007.check import check
    with pytest.raises(ValueError):
        check(config, out)
