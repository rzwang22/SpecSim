import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

from experiments.E008.fixtures import inputs, raw
from specsim import e008

ROOT = Path("experiments/E008")
NINE = "works steps requests summary candidates allocations quotes tokens intervals".split()


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def example(tmp):
    cfg = tmp / "config"
    cfg.write_bytes(raw(next(c for c in inputs() if c["id"] == "n7t11"), *inputs("edges")[5:9]))
    out = tmp / "run"
    e008.run(cfg, out)
    return cfg, out


def seal(out):
    path = out / "manifest.json"
    meta = json.loads(path.read_bytes())
    meta["sha256"] = {n: sha256((out / n).read_bytes()).hexdigest() for n in meta["sha256"]}
    path.write_text(json.dumps(meta))


def audit(cfg, out):
    from experiments.E008.check import check

    check(cfg, out)


def test_replay_without_inputs_execution_or_strategy(tmp_path, monkeypatch):
    import specsim.policies as p
    from specsim.engine import Engine

    cfg, out = example(tmp_path)
    audit(cfg, out)
    cfg.unlink()

    def banned(*a, **k):
        pytest.fail("online dependency")

    monkeypatch.setattr(Engine, "run", banned)
    monkeypatch.setattr(e008, "parse", banned)
    monkeypatch.setattr(p, "POLICIES", {})
    e008.rebuild(out / "events.jsonl", tmp_path / "new")
    for k in NINE:
        f = k + ".csv"
        assert (out / f).read_bytes() == (tmp_path / "new" / f).read_bytes()
    missed = [json.loads(s) for s in (out / "arrivals.jsonl").read_bytes().splitlines()]
    assert any(r["unarrived_ids"] == ["N"] and r["arrived"] == 5 and r["planned"] == 6 for r in missed)


def test_reject_bad_traces(tmp_path):
    cfg, out = example(tmp_path)
    source = out / "events.jsonl"
    events = [json.loads(s) for s in source.read_bytes().splitlines()]
    trial = next(r["case_id"] for r in events if r["case_id"].endswith("base-efficiency-B9"))
    base = [r for r in events if r["case_id"] == trial]
    for change in (
        "early",
        "arrival",
        "replace",
        "repeat",
        "cost",
        "rows",
        "selection",
        "drop",
        "double",
        "swap_case",
        "start_after_stop",
        "advance",
        "rank",
        "leak",
        "clock",
        "queued",
    ):
        ev = json.loads(json.dumps(base))

        def one(kind, **kw):
            return next(e for e in ev if e["event"] == kind and all(e[k] == v for k, v in kw.items()))

        def ahead(a, b):
            ev.remove(a)
            ev.insert(ev.index(b), a)

        if change == "early":
            ahead(one("commit"), one("sync"))
        elif change == "arrival":
            ahead(one("arrival", request_id="L0"), one("release", stage="V"))
        elif change == "replace":
            one("start", stage="V")["members"][0] = "L0"
        elif change == "repeat":
            ev.insert(ev.index(one("admit")), one("admit").copy())
        elif change == "cost":
            one("start", stage="V")["execution"]["duration_us"] += 1
        elif change == "rows":
            one("start", stage="V")["rows"] += 1
        elif change == "selection":
            one("select")["analysis"]["quotes"][0]["step_us"] += 1
        elif change == "drop":
            one("commit")["tokens"].pop()
        elif change == "double":
            one("commit")["tokens"].append("a")
        elif change == "swap_case":
            one("commit")["case_id"] = "another"
        elif change == "start_after_stop":
            ev.insert(-1, dict(one("create"), t_us=ev[-1]["t_us"]))
        elif change == "advance":
            ahead(one("admit", request_id="L0"), one("arrival", request_id="L0"))
        elif change == "rank":
            one("arrival")["rank"] = True
        elif change == "leak":
            one("scenario")["order"] = ["R"]
        elif change == "queued":
            one("step")["waiting"] = ["L0"]
        else:
            one("arrival", request_id="L0")["t_us"] = 11.0
        for i, e in enumerate(ev, 1):
            e["seq"] = i
        source.write_text("".join(json.dumps(e) + "\n" for e in ev))
        with pytest.raises(ValueError):
            e008.rebuild(source, tmp_path / "bad")
        assert not (tmp_path / "bad").exists(), change


def test_admission_must_follow_recycle_and_legal_retire_reordering(tmp_path):
    cfg = tmp_path / "cfg"
    cfg.write_bytes(raw(inputs("edges")[2], next(c for c in inputs() if c["id"] == "n7t11")))
    out = tmp_path / "out"
    e008.run(cfg, out)
    path = out / "events.jsonl"
    events = [json.loads(line) for line in path.read_bytes().splitlines()]

    def save():
        counters = {}
        for e in events:
            key = e["case_id"]
            counters[key] = e["seq"] = counters.get(key, 0) + 1
        path.write_text("".join(json.dumps(e) + "\n" for e in events))

    i = next(
        i
        for i, e in enumerate(events[:-1])
        if e["event"] == events[i + 1]["event"] == "retire" and e["request_id"] == events[i + 1]["request_id"]
    )
    events[i], events[i + 1] = events[i + 1], events[i]
    save()
    e008.rebuild(path, tmp_path / "ok")
    seal(out)
    audit(cfg, out)
    admit = next(
        e
        for e in events
        if e["event"] == "admit" and e["request_id"] == "T" and e["case_id"].endswith("efficiency-B2")
    )
    events.remove(admit)
    index = next(
        i for i, e in enumerate(events) if e["event"] == "recycle" and e["case_id"] == admit["case_id"]
    )
    events.insert(index, admit)
    save()
    with pytest.raises(ValueError):
        e008.rebuild(path, tmp_path / "bad")


def test_every_resealed_table(tmp_path):
    cfg, out = example(tmp_path)
    audit(cfg, out)
    for table, field in zip(
        NINE + ["members", "pairs", "counts", "best"],
        "duration_us idle wait_us idle_us score selected numerator gap_us queued rank reference_id valid_n best_budgets".split(),
        strict=True,
    ):
        path = out / (table + ".csv")
        original = path.read_bytes()
        rows = read(path)
        rows[0][field] = "invalid"
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0])
            w.writeheader()
            w.writerows(rows)
        seal(out)
        with pytest.raises(ValueError) as exc:
            audit(cfg, out)
        assert table in str(exc.value) and field in str(exc.value) and rows[0]["case_id"] in str(exc.value)
        path.write_bytes(original)
    for name, field in [("arrivals", "unarrived_ids"), ("registrations", "work_id"), ("events", "t_us")]:
        path = out / (name + ".jsonl")
        original = path.read_bytes()
        rows = [json.loads(s) for s in original.splitlines()]
        rows[0][field] = "wrong"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        seal(out)
        with pytest.raises(ValueError):
            audit(cfg, out)
        path.write_bytes(original)


def test_same_wrong_statistics_and_missing_values(tmp_path):
    cfg, out = example(tmp_path)
    for table, column, group, value in [
        ("requests", "tpot_decode_us", "n7t11-base-efficiency", "35"),
        ("summary", "e2e_us_p95", "zeros", "0"),
        ("summary", "queue_area_us", "n7", "100"),
        ("pairs", "speedup", "draftgap", "1.0"),
        ("tokens", "gap_us", "n7", "8"),
    ]:
        file = out / (table + ".csv")
        data = read(file)
        saved = file.read_bytes()
        row = next(r for r in data if r["case_id"].startswith(group))
        row[column] = value
        with file.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=data[0])
            w.writeheader()
            w.writerows(data)
        seal(out)
        with pytest.raises(ValueError, match=column):
            audit(cfg, out)
        file.write_bytes(saved)


def test_standard_library_empty_unusual_fields_and_no_clobber(tmp_path):
    cfg, out = tmp_path / "cfg", tmp_path / "run"
    cases = inputs("edges")[7:9]
    cases[0].update(id='测\n"\r,试', policies=["global"])
    cases[1]["requests"][0]["id"] = '号"\n,\r'
    cfg.write_bytes(raw(*cases))
    e008.run(cfg, out)
    subprocess.run([sys.executable, "-S", str(ROOT / "check.py"), str(out), "--config", str(cfg)], check=True)
    for name in ("quotes", "works", "steps", "allocations", "candidates", "tokens", "best"):
        assert not read(out / (name + ".csv")) and (out / (name + ".csv")).stat().st_size > 0
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    with pytest.raises(FileExistsError):
        e008.run(cfg, out)
    assert before == {p.name: p.read_bytes() for p in out.iterdir()}


def test_output_cleanup_and_two_identical_wrong_exports(tmp_path, monkeypatch):
    cfg = tmp_path / "cfg"
    cfg.write_bytes(raw(inputs("edges")[0]))
    real = e008.write_csv

    def fail(path, rows, fields):
        real(path, rows, fields)
        if path.name == "requests.csv":
            raise OSError("injected failure")

    monkeypatch.setattr(e008, "write_csv", fail)
    with pytest.raises(OSError):
        e008.run(cfg, tmp_path / "out")
    assert list(tmp_path.iterdir()) == [cfg]

    def drift(path, rows, fields):
        if path.name == "summary.csv":
            rows[0]["peak_queue"] += 1
        real(path, rows, fields)

    monkeypatch.setattr(e008, "write_csv", drift)
    for name in ("out", "again"):
        e008.run(cfg, tmp_path / name)
        with pytest.raises(ValueError, match="peak_queue"):
            audit(cfg, tmp_path / name)
    assert (tmp_path / "out/summary.csv").read_bytes() == (tmp_path / "again/summary.csv").read_bytes()
