import json
import csv

import pytest

from test_e010_d import case, prepare, blocks, reseal, seal, audit
from experiments.E010.generate import empty, terms
from experiments.E010.check import check
from specsim.e010 import rebuild


def test_linked(tmp_path):
    cfg, out = prepare(tmp_path, case())
    from experiments.E010.evidence import verify_anchors
    from experiments.E010.study import scan

    anchors = tmp_path / "proof.jsonl"
    records = list(scan(json.loads(cfg.read_text())))

    def save(values):
        anchors.write_text("".join(json.dumps(v) + "\n" for v in values))

    save(records)
    expected = check(cfg, out)
    verify_anchors(cfg, expected, anchors)
    for field, value in [
        ("actions", [4]),
        ("physical_rows", [4]),
        ("passed", True),
        ("jobs", 2),
        ("events", False),
    ]:
        save([records[0], dict(records[1], **{field: value})])
        with pytest.raises(ValueError, match=field):
            verify_anchors(cfg, expected, anchors)
    for arr in [records[:1], records + [records[0]]]:
        save(arr)
        with pytest.raises(ValueError):
            verify_anchors(cfg, expected, anchors)


def test_equivalent(tmp_path):
    d = case("four", "wide", ("deadline", "split", "first_only"))
    cfg, out = prepare(tmp_path, json.loads(json.dumps(d, sort_keys=True)))
    audit(tmp_path, cfg, out)
    p = tmp_path / "equiv"
    p.mkdir()
    _, other = prepare(p, d)
    for name in ["events.jsonl", "registrations.jsonl", "effective.json", "slo.csv"]:
        assert (out / name).read_bytes() == (other / name).read_bytes()


def test_true_tie(tmp_path):
    d = case("four", "wide")
    c = d["cases"][0]
    c["m"] = 5
    c["requests"].append(empty("E"))
    c["objectives"]["wide"]["E"] = terms(10**6, 10**6)
    cfg, out = prepare(tmp_path, d)
    groups = blocks(out)
    choice = next(e for e in groups[-1] if e["event"] == "decision")
    assert choice["a"] == 4 and choice["offers"][0]["score"][:3] == choice["offers"][3]["score"][:3]
    choice["a"] = 1
    reseal(out, groups)
    with pytest.raises(ValueError):
        check(cfg, out)
    with pytest.raises(ValueError):
        rebuild(out / "events.jsonl", tmp_path / "again")


@pytest.mark.parametrize("kind", ["equal", "registration", "ar_duplicate", "mistimed", "outside"])
def test_resealed(kind, tmp_path):
    d = case("four", "equal", ("deadline", "fill"))
    cfg, out = prepare(tmp_path, d)
    if kind == "equal":
        rows = blocks(out)
        choice = next(e for e in rows[-2] if e["event"] == "decision")
        p = choice["offers"][-1]["people"][0]
        assert p["predicted_us"] == p["deadline_us"] == 11 and p["late_us"] == 0
        p["late_us"] = 1
        reseal(out, rows)
        with pytest.raises(ValueError):
            rebuild(out / "events.jsonl", tmp_path / "replay")
    elif kind == "registration":
        path = out / "registrations.jsonl"
        rows = list(map(json.loads, path.read_text().splitlines()))
        rows[0]["t_us"] += 1
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        seal(out, path.name)
    elif kind == "ar_duplicate":
        path = out / "runs.csv"
        with path.open() as f:
            first = next(csv.DictReader(f))
        assert first["policy"] == "ar_single"
        with path.open("a") as f:
            csv.writer(f).writerow(first.values())
        seal(out, path.name)
    else:
        rows = blocks(out)
        for r in rows:
            if r[0]["admission"]["rule"] == "fill":
                arrivals = [e for e in r if e["event"] == "arrival"]
                arrivals[1]["period_us"] += 1
                if kind == "mistimed":
                    r[1]["period_us"] = arrivals[1]["period_us"]
        reseal(out, rows)
        # A positive, self-consistent change to an unused budget is visible only with the plan.
        rebuild(out / "events.jsonl", tmp_path / "replay")
    with pytest.raises(ValueError):
        check(cfg, out)
