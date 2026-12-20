"""Post-export checks must still work if repeated projections agree on the same mistake."""
import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

import experiments.E007.contrast as projection
from experiments.E007.check import check as primary
from experiments.E007.hindsight import enumerate_paths
from specsim.e007 import run
from test_e007_r1_export import prepare, sample

PLAN = Path("experiments/E007-R1/hindsight.json")
CLI = Path("experiments/E007/check_analysis.py")
FOCUS = "main-bucket2-efficiency-B6"


def final(*args, **kwargs):
    from experiments.E007.check_analysis import check
    return check(*args, **kwargs)


def generate(tmp, *cases):
    cfg, out = prepare(tmp, *cases)
    projection.contrast(cfg, out)
    return cfg, out


def change(path, field, value, match=None):
    with path.open(encoding="utf-8", newline="") as f:
        table = list(csv.DictReader(f))
    row = next(r for r in table if match is None or match(r))
    actual, row[field] = row[field], value
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        w.writeheader()
        w.writerows(table)
    return actual


def rejects(cfg, out, file, field, *keys, **kwargs):
    with pytest.raises(ValueError) as err:
        final(cfg, out, **kwargs)
    diagnostic = str(err.value)
    assert all(k in diagnostic for k in (file, field, "key", *keys)), diagnostic


@pytest.mark.parametrize("table,field,before,after", [
    ("quotes.csv", "step_us", "11", "21"), ("quotes.csv", "numerator", "3800", "3810"),
    ("contrasts.csv", "vs_trim_us", "-1", "9"), ("contrasts.csv", "ar_us", "15", "25")])
def test_separate_business_mutations_pass_primary_only(tmp_path, table, field, before, after):
    cfg, out = generate(tmp_path, sample())
    assert change(out / table, field, after,
                  lambda r: r["case_id"] == FOCUS and r.get("chosen", "True") == "True") == before
    primary(cfg, out)
    rejects(cfg, out, table, field, "main", "bucket2")


def test_same_wrong_projection_in_both_runs(tmp_path, monkeypatch):
    original = projection.price_rows

    def drift(events):
        for q in original(events):
            if q["chosen"]:
                q["step_us"] += 10
            yield q

    monkeypatch.setattr(projection, "price_rows", drift)
    cfg, first = generate(tmp_path, sample())
    second = tmp_path / "second"
    run(cfg, second)
    projection.contrast(cfg, second)
    assert (first / "quotes.csv").read_bytes() == (second / "quotes.csv").read_bytes()
    for out in first, second:
        primary(cfg, out)
        rejects(cfg, out, "quotes.csv", "step_us", "main")


def test_schema_set_and_multiplicity(tmp_path):
    cfg, out = generate(tmp_path, sample())
    for file in ("quotes.csv", "contrasts.csv", "members.csv", "pairs.csv", "counts.csv"):
        path = out / file
        raw = path.read_bytes()
        head, row, rest = raw.split(b"\n", 2)
        # case_id in the first column of contrasts is data. Mutate every key component.
        alien = b",".join([b"alien"] * len(head.split(b",")))
        for bad, column in [
            (b"bad,"+raw, "header"), (raw + row + b"\n", "duplicate"),
            (head+b"\n"+rest, "missing"), (raw + alien + b"\n", "extra"),
            (raw + b"orphan\n", "width"),
        ]:
            path.write_bytes(bad)
            rejects(cfg, out, file, column)
        path.write_bytes(raw)
    final(cfg, out)


def test_prices_coverage_reuse_and_denominators(tmp_path):
    case = sample()
    case["budgets"] = [4, 6]
    cfg, out = generate(tmp_path, case)
    for table, mutations in {
        "quotes": "k L P H idle fallback V_us penalty_us chosen work_id select_us n clipped B",
        "contrasts": "status control_id ar_reused ar_duplicate_of accepted latest_stop_us V_busy_us declined",
        "members": "case_id covered status rank drain_us D_busy_us",
        "pairs": "reference_id speedup delta_us status reason",
        "counts": "valid total faster tied slower gap zero",
    }.items():
        file = table+".csv"
        path = out / file
        original = path.read_bytes()
        for field in mutations.split():
            change(path, field, "wrong")
            rejects(cfg, out, file, field)
            path.write_bytes(original)
    final(cfg, out)


def test_missing_or_invalid_pairs_cannot_receive_ranks_or_numbers(tmp_path):
    cfg = Path("experiments/E007-R1/cases.json")
    out = tmp_path / "partial"
    run(cfg, out)
    projection.contrast(cfg, out)
    final(cfg, out)
    assert change(out / "pairs.csv", "speedup", "1.0", lambda r: bool(r["reason"])) == ""
    rejects(cfg, out, "pairs.csv", "speedup", "rotation")


def test_no_quotes_and_no_hindsight_request(tmp_path, capsys):
    for key in ("empty", "zero", "missing", "target", "emptytree"):
        p = tmp_path / key
        p.mkdir()
        cfg, out = generate(p, sample(key))
        final(cfg, out)
        assert "hindsight skipped" in capsys.readouterr().out
    cfg, out = generate(tmp_path, sample(policies=["trim", "efficiency"]),
                        sample("eos", policies=["progress"]), sample("budget", policies=["global", "trim"]))
    final(cfg, out)


def test_standard_library_and_unusual_fields(tmp_path):
    case = sample(policies=["efficiency", "trim"])
    case["id"] = '场,\r"\n景'
    cfg, out = generate(tmp_path, case)
    result = subprocess.run([sys.executable, "-S", str(CLI.resolve()), str(out), "--config", str(cfg)],
                            cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "hindsight skipped" in result.stdout


def formal_search(tmp_path):
    cases = json.loads(Path("experiments/E007/cases.json").read_bytes())["cases"][:2]
    histories = []
    for c in cases:
        c["models"] = [m for m in c["models"] if m["id"] in ("exact2", "bucket2")]
        histories.extend(enumerate_paths(c, 6, m) for m in c["models"])
    cfg, out = generate(tmp_path, *cases)
    (out / "hindsight.jsonl").write_text("".join(json.dumps(h)+"\n" for h in histories), encoding="utf-8")
    return cfg, out


def test_exhaustive_hindsight_keys_states_paths_and_extrema(tmp_path):
    cfg, out = formal_search(tmp_path)
    final(cfg, out, plan=PLAN)
    file = "hindsight.jsonl"
    f = out / file
    lines = f.read_bytes().splitlines()
    for field in ("paths", "states", "kept", "chosen", "quotes", "numerator", "fastest_ks", "fastest_us",
                  "local_us", "local_ks", "regret_us", "local", "drain_us"):
        h = json.loads(lines[0])
        if field in ("paths", "states", "fastest_ks", "local_ks"):
            h[field].pop()
        elif field in ("quotes", "kept"):
            h["states"][0][field].pop()
        elif field == "chosen":
            h["states"][0][field] = 99
        elif field == "numerator":
            h["states"][0]["quotes"][0][field] += 1
        elif field == "local":
            h["paths"][0][field] = int(h["paths"][0][field])
        elif field == "drain_us":
            h["paths"][0][field] += 1
        else:
            h[field] += 1
        f.write_bytes(b"\n".join([json.dumps(h).encode(), *lines[1:]])+b"\n")
        rejects(cfg, out, file, field, "main", plan=PLAN)
    f.write_bytes(b"\n".join(lines[1:]))
    rejects(cfg, out, file, "missing", "main", plan=PLAN)
    f.write_bytes(b"\n".join(lines*2))
    rejects(cfg, out, file, "duplicate", "main", plan=PLAN)
    f.unlink()
    rejects(cfg, out, file, "missing", plan=PLAN)


def test_incomplete_alternative_cannot_certify_optimum(tmp_path):
    case = sample(policies=["efficiency"])
    # Only k=0 requires this tape. Efficiency's measured branch is still complete.
    for field in ("drafts", "scores"):
        del case["requests"][0][field]["a"]
    cfg, out = generate(tmp_path, case)
    plan = tmp_path / "plan"
    plan.write_text('[{"case":"main","model":"bucket2","budget":6}]', encoding="utf-8")
    (out / "hindsight.jsonl").write_text('{}\n', encoding="utf-8")
    rejects(cfg, out, "hindsight.jsonl", "incomplete", "main", plan=plan)


def test_independent_of_tested_projections_and_registries(tmp_path, monkeypatch):
    cfg, out = formal_search(tmp_path)
    import experiments.E007.eligibility as eligibility
    import experiments.E007.hindsight as hindsight
    import specsim.policies as registries

    def forbidden(*a, **kw):
        raise AssertionError("tested code was called")

    for module, names in [(projection, ("contrast", "price_rows", "compare", "counts")),
                          (eligibility, ("compare", "counts", "status")),
                          (hindsight, ("enumerate_paths", "choices"))]:
        for name in names:
            monkeypatch.setattr(module, name, forbidden)
    for name in ("POLICIES", "PRICED_AUDITS", "AUDITS"):
        monkeypatch.setattr(registries, name, {})
    final(cfg, out, plan=PLAN)
