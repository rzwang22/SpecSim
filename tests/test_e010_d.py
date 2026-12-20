import csv
from copy import deepcopy
from itertools import groupby
import json
import subprocess
import sys

import pytest
from experiments.E010.generate import matrix, terms
from specsim.online import simulate
from specsim.service import observe
from test_e009_d import seal, csvrows
from test_e010_b import four


def case(name="four", objective="tight", rules=("deadline",)):
    c = next(c for c in matrix()["cases"] if c["id"] == name)
    c.update(rules=list(rules), policies=["trim"], objectives={objective: c["objectives"][objective]})
    return dict(version=3, cases=[c])


def prepare(tmp, doc):
    from specsim.e010 import run

    cfg, out = tmp / "config.json", tmp / "trial"
    cfg.write_text(json.dumps(doc))
    run(cfg, out)
    return cfg, out


def audit(tmp, cfg, out):
    from specsim.e010 import rebuild
    from experiments.E010.check import check

    check(cfg, out)
    dest = tmp / "replay"
    rebuild(out / "events.jsonl", dest)
    tables = list(dest.glob("*.csv"))
    assert len(tables) == 16
    for path in tables:
        assert path.read_bytes() == (out / path.name).read_bytes(), path.name


def test_existing_positive():
    d = observe(simulate(**four(), admission="deadline"))
    assert d["slo"][0]["passed"] == 4


@pytest.mark.parametrize(
    "name,obj,rescued,lost",
    [
        ("four", "tight", ["A"], []),
        ("resident", "strict", ["A"], []),
        ("tree", "tight", [], ["B", "C", "D"]),
        ("long", "long", [], []),
    ],
)
def test_outcomes(tmp_path, name, obj, rescued, lost):
    d = matrix()
    d["cases"] = [c for c in d["cases"] if c["id"] == name]
    cfg, out = prepare(tmp_path, d)
    audit(tmp_path, cfg, out)
    pairs = [r for r in csvrows(out, "comparisons") if r["policy"] == "trim" and r["objective"] == obj]
    (r,) = [r for r in pairs if r["test"] == "deadline" and r["reference"] == "split"]
    assert (json.loads(r["rescued"]), json.loads(r["lost"])) == (rescued, lost)
    assert int(r["delta_passed"]) == len(rescued) - len(lost)
    if name == "long":
        (r,) = [r for r in pairs if r["test"] == "deadline" and r["reference"] == "fill"]
        assert json.loads(r["lost"]) == ["L"] and len(json.loads(r["rescued"])) == 8
    if name == "four":
        assert int(r["response_worse"]) == 3 and int(r["response_max_delta"]) == 5
    assert sum(1 for r in pairs if r["reference"] == "AR/deadline") == 1
    assert all(r["valid_n"] == "1" for r in pairs)


def blocks(out):
    with (out / "events.jsonl").open() as f:
        return [list(group) for _, group in groupby(map(json.loads, f), lambda r: r["case_id"])]


def reseal(out, groups):
    with (out / "events.jsonl").open("w") as f:
        for rows in groups:
            for i, r in enumerate(rows, 1):
                f.write(json.dumps(dict(r, seq=i)) + "\n")
    seal(out, "events.jsonl")


@pytest.mark.parametrize(
    "kind",
    [
        "swap_budget",
        "early",
        "off_by_one",
        "count_commits",
        "reset",
        "omit_deferred",
        "C",
        "H",
        "late",
        "score",
        "scored",
        "predicted",
        "tie",
        "duplicate",
        "future",
        "legal_substitution",
        "period",
        "wrong_rank",
        "wrong_time",
        "use_bool",
        "skip_action",
        "phantom",
    ],
)
def test_mutation(kind, tmp_path):
    from specsim.e010 import rebuild
    from experiments.E010.check import check

    name, obj = (
        ("multiple", "strict") if kind in ("count_commits", "reset", "period") else ("four", "tight")
    )
    cfg, out = prepare(tmp_path, case(name, obj))
    groups = blocks(out)
    original = deepcopy(groups)
    rows = groups[-1]
    decisions = [e for e in rows if e["event"] == "decision"]
    d = decisions[int(name == "multiple")]
    q = d["offers"][0]
    people = q["people"]
    p = people[0]
    arrivals = [e for e in rows if e["event"] == "arrival"]
    if kind == "swap_budget":
        a, b = arrivals[:2]
        a["first_budget_us"], b["first_budget_us"] = b["first_budget_us"], a["first_budget_us"]
    elif kind == "period":
        arrivals[0]["period_us"] += 1
    elif kind == "early":
        rows[0]["first_budget_us"] = 6
    elif kind == "off_by_one":
        p["j"] += 1
    elif kind == "count_commits":
        assert p["j"] == 3
        p["j"] = 2
    elif kind == "reset":
        p["deadline_us"] = d["t_us"] + 6
    elif kind == "omit_deferred":
        people.pop()
    elif kind in ("C", "H"):
        q[kind] += 1
    elif kind == "score":
        q["score"][0] += 1
    elif kind == "scored":
        p["scored"] = False
    elif kind == "predicted":
        p["predicted_us"] = q["H"]
    elif kind == "late":
        p["late_us"] += 1
    elif kind == "tie":
        q["score"][-1] *= -1
    elif kind == "duplicate":
        rows.insert(d["seq"], d.copy())
    elif kind == "future":
        d["next_arrival"] = 100
    elif kind == "wrong_rank":
        p["rank"] += 1
    elif kind == "wrong_time":
        d["t_us"] += 1
    elif kind == "use_bool":
        p["j"] = True
    elif kind == "skip_action":
        d["offers"].pop()
    elif kind == "phantom":
        q["actual_us"] = 5
    else:
        from specsim.service_plan import normalize, plans

        tag, args = list(plans(normalize(cfg.read_bytes())))[-1]
        replaced = simulate(**dict(args, admission="split"))
        replaced[0]["admission"]["rule"] = "deadline"
        for event in replaced:
            if event["event"] == "decision":
                event.update(rule="deadline", offers=d["offers"])
        groups[-1] = replaced
    assert json.dumps(groups) != json.dumps(original)
    reseal(out, groups)
    with pytest.raises(ValueError):
        check(cfg, out)
    with pytest.raises(ValueError):
        rebuild(out / "events.jsonl", tmp_path / "replay")
    assert not (tmp_path / "replay").exists()


@pytest.mark.parametrize(
    "file,col,value",
    [
        ("slo_tokens", "late_us", "1"),
        ("slo_requests", "prefix_ok", "False"),
        ("slo", "eligible", "100"),
        ("forecasts", "actual_us", "99999"),
        ("runs", "passed", "55"),
        ("comparisons", "valid_n", "42"),
        ("fixed", "best_pass", "[]"),
        ("impacts", "saved", "2"),
        ("slo", "tpot_n", "4"),
        ("comparisons", "reference_id", "invalid"),
        ("slo", "prefix_rate", "1.0"),
    ],
)
def test_csv_tamper(tmp_path, file, col, value):
    from experiments.E010.check import check

    d = case("four", "equal", ("deadline", "split", "fill", {"cap": 1}, {"cap": 2}, {"cap": 3}))
    if col == "prefix_rate":
        d["cases"][0]["requests"][0]["drafts"] = {}
    cfg, out = prepare(tmp_path, d)
    rows = csvrows(out, file)
    r = next(r for r in rows if r[col] != value)
    r[col] = value
    with (out / (file + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(r))
        w.writeheader()
        w.writerows(rows)
    seal(out, file + ".csv")
    with pytest.raises(ValueError, match=file):
        check(cfg, out)


@pytest.mark.parametrize(
    "edge", ["empty", "zero", "gap", "miss", "eos", "rearrange", "future", "sparse", "fixed", "exact"]
)
def test_edges(tmp_path, edge):
    d = case()
    c = d["cases"][0]
    members = c["requests"]
    b = c["objectives"]["tight"]
    if edge == "empty":
        members.clear()
        b.clear()
    if edge == "zero":
        for r in members:
            r["limit"] = 0
    if edge in ("gap", "future", "miss"):
        members[-1]["arrival_us"] = 500
        if edge == "miss":
            members[0].update(limit=2, private_target="a", drafts={"": [], "a": []})
            b["A"] = terms(1)
        else:
            members[0]["drafts"] = {}
    if edge == "eos":
        members[0]["private_target"] = "␃"
    if edge in ("fixed", "exact"):
        c["models"] = [dict(kind=edge, id="x-y")]
    if edge == "rearrange":
        c["rules"] = ["fill"]
    cfg, out = prepare(tmp_path, d)
    if edge == "rearrange":
        groups = blocks(out)
        log = groups[-1]
        draft = [i for i, e in enumerate(log) if e["event"] == "draft_read"]
        i, j = draft[:2]
        log[i], log[j] = log[j], log[i]
        reseal(out, groups)
    audit(tmp_path, cfg, out)
    if edge == "future":
        from experiments.E010.check import check

        b["D"] = terms(888)
        cfg.write_text(json.dumps(d))
        with pytest.raises(ValueError):
            check(cfg, out)
    if edge == "miss":
        assert int(csvrows(out, "slo")[-1]["censored_miss"]) == 1
    if edge in ("zero", "empty", "rearrange"):
        assert not csvrows(out, "forecasts")
    assert any(r["reason"] == "missing" for r in csvrows(out, "comparisons"))


def test_independence(tmp_path):
    cfg, out = prepare(tmp_path, case())
    code = """import sys
from pathlib import Path
from specsim.e010 import rebuild
rebuild(Path(sys.argv[1]),Path(sys.argv[2]))
assert not set(sys.modules).intersection(('specsim.engine','specsim.online','specsim.admission',
 'specsim.policies','specsim.prefix','specsim.service_plan','experiments.E010.reference'))
"""
    subprocess.run(
        [sys.executable, "-S", "-c", code, str(out / "events.jsonl"), str(tmp_path / "replay")], check=True
    )
    code = """import sys
from pathlib import Path
from experiments.E010.check import check
check(Path(sys.argv[1]),Path(sys.argv[2]))
assert not set(sys.modules).intersection(('specsim.engine','specsim.service','specsim.admission',
 'specsim.online','specsim.pricing','specsim.admission_replay','specsim.service_plan','specsim.e010'))
"""
    subprocess.run([sys.executable, "-S", "-c", code, str(cfg), str(out)], check=True)


@pytest.mark.parametrize("error", ["reuse", "boolean", "missing", "extra", "duplicate"])
def test_invalid(tmp_path, error):
    from specsim.e010 import run

    d = case()
    c = d["cases"][0]
    if error == "reuse":
        c["rules"] = ["fill", {"cap": 4}]
    if error == "boolean":
        c["objectives"]["tight"]["B"]["period_us"] = True
    if error == "missing":
        c["objectives"]["tight"].pop("B")
    if error == "extra":
        c["objectives"]["tight"]["B"]["limit"] = 3
    raw = json.dumps(d)
    if error == "duplicate":
        raw = raw.replace('"version": 3', '"version": 3,"version": 3')
    cfg = tmp_path / "config"
    cfg.write_text(raw)
    with pytest.raises(ValueError):
        run(cfg, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_exclusive(tmp_path):
    from specsim.e010 import run

    cfg, out = prepare(tmp_path, case())
    with pytest.raises(FileExistsError):
        run(cfg, out)
