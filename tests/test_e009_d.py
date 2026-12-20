"""Two independent entry points, each challenged after resealing the actual files."""

import csv
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sys

import pytest

from experiments.E009.generate import matrix, plan, old
from specsim.admission_plan import parse_plan
from specsim.admission_replay import replay
from specsim.online import simulate
from test_e009_a import first, req


def csvrows(out, name):
    with (out / (name + ".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def prepare(tmp, doc):
    from specsim.e009 import run

    cfg, out = tmp / "config.json", tmp / "run"
    cfg.write_text(json.dumps(doc))
    run(cfg, out)
    return cfg, out


def seal(out, file):
    p = out / "manifest.json"
    manifest = json.loads(p.read_bytes())
    manifest["sha256"][file] = sha256((out / file).read_bytes()).hexdigest()
    if file == "events.jsonl":
        manifest["events"] = len((out / file).read_bytes().splitlines())
    p.write_text(json.dumps(manifest))


def example(group, rule):
    if group == "a0":
        c = json.loads(Path("experiments/E009-A0/normal.json").read_bytes())["cases"][0]
    elif group in ("c1", "small"):
        c = next(c for c in old("cases") if c["id"] == "n7t11")
        c["models"] = [c["models"][-1 if group == "small" else 0]]
        c["policies"] = ["efficiency"]
    else:
        c = matrix()["c4"]["cases"][0]
        c["policies"] = ["efficiency"]
        if group == "gap":
            c["requests"][0]["drafts"] = {}
    return dict(cases=[c], rules=[rule], version=2)


def test_pure_works_without_policies(monkeypatch):
    log = simulate(**first(), admission="split")
    for k in [
        "specsim.admission",
        "specsim.engine",
        "specsim.online",
        "specsim.policies",
        "specsim.prefix",
    ]:
        monkeypatch.setitem(sys.modules, k, None)
    assert replay(log)["summary"][0]["queue_area_us"] == 19


@pytest.mark.parametrize(
    "raw",
    [
        '{"version":2,"cases":[],"cases":[],"rules":[]}',
        '{"version":2,"cases":[],"rules":[{"cap":1,"cap":2}]}',
    ],
)
def test_duplicate(raw):
    with pytest.raises(ValueError, match="duplicate"):
        parse_plan(raw)


def audit(tmp, cfg, out):
    from specsim.e009 import rebuild
    from experiments.E009.check import check

    check(cfg, out)
    dest = tmp / "replay"
    rebuild(out / "events.jsonl", dest)
    assert len(list(dest.glob("*.csv"))) == 12
    for p in dest.iterdir():
        assert p.read_bytes() == (out / p.name).read_bytes()


def test_results(tmp_path):
    p = matrix()["c2"]
    p["cases"] = [c for c in p["cases"] if "trim" in c["policies"]]
    cfg, out = prepare(tmp_path, p)
    audit(tmp_path, cfg, out)
    assert len(csvrows(out, "members")) == 33
    assert [json.loads(r["caps"]) for r in csvrows(out, "best") if r["metric"] == "drain_us"] == [
        [4],
        [4, 8, 9],
        [4, 8, 9],
    ]
    assert all(r["valid_n"] == "1" for r in csvrows(out, "pairs"))
    from specsim.e009 import run

    with pytest.raises(FileExistsError):
        run(cfg, out)


def test_intervals(tmp_path):
    cfg, out = prepare(tmp_path, matrix()["c4"])
    audit(tmp_path, cfg, out)
    tail = {r["case_id"]: r for r in csvrows(out, "admission_requests") if r["request_id"] == "L"}
    assert [tail["long-base-trim-B9@" + r]["deferred_us"] for r in ("fill", "split", "split_guard")] == [
        "0",
        "38",
        "19",
    ]
    assert all(int(row["deferred_count"]) <= 1 for k, row in tail.items() if k.endswith("@split_guard"))


@pytest.mark.parametrize(
    "variant", ["empty", "zero", "fifo", "eos", "d", "v", "fixed", "exact", "all_edges"]
)
def test_edge(tmp_path, variant):
    doc = example("a0", "fill")
    c = doc["cases"][0]
    c["id"] = 't-京,\r\n"'
    if variant in ("empty", "zero"):
        c["requests"] = [] if variant == "empty" else [req("Z", 10**9, 0)]
    if variant in ("fifo", "fixed", "exact"):
        c.update(
            m=1, requests=[dict(req(f"r{i}", 0, 1), method="tree", drafts={"": []}) for i in range(20)]
        )
        if variant == "exact":
            c["models"] = [dict(id="a-b", kind="exact")]
        if variant != "fifo":
            doc["rules"] = ["split"]
    if variant == "eos":
        c["requests"][0]["private_target"] = "␃"
    if variant in ("d", "v"):
        stop = 2 if variant == "d" else 10
        c["requests"][0].update({"drafts": {}, "scores": {}} if variant == "d" else {"private_target": "a"})
        c["requests"] += [req("T", stop, 1), req("Z", stop, 0), req("F", 10**10, 1)]
    if variant == "all_edges":
        doc = dict(version=2, cases=old("edges"), rules=["fill", "split_guard"])
    cfg, out = prepare(tmp_path, doc)
    audit(tmp_path, cfg, out)
    if variant in ("empty", "zero"):
        assert not csvrows(out, "decisions") and not csvrows(out, "admission_quotes")
    if variant in ("d", "v"):
        assert json.loads((out / "arrivals.jsonl").read_text().splitlines()[-1])["unarrived_ids"] == ["F"]
    if variant == "fifo":
        assert all(r["deferred_us"] == "0" for r in csvrows(out, "admission_requests"))
    if variant != "all_edges":
        assert any(r["reason"] == "missing" for r in csvrows(out, "pairs"))


def edit(rows, name):
    def find(kind, i=0, **match):
        return [e for e in rows if e["event"] == kind and all(e[k] == v for k, v in match.items())][i]

    def move(x, y):
        rows.remove(x)
        rows.insert(rows.index(y), x)

    d = find("decision")
    if name == "early":
        move(find("decision", 2), find("recycle"))
    elif name == "enqueue":
        move(d, find("enqueue"))
    elif name == "midstep":
        move(find("admit"), find("start", 1))
    elif name == "gap":
        rows.insert(-1, find("step").copy())
    elif name in ("duplicate", "missing"):
        if name == "duplicate":
            rows.insert(rows.index(d), d.copy())
        else:
            rows.remove(d)
    elif name == "fifo":
        find("admit")["request_id"] = find("admit", 1)["request_id"]
    elif name == "slot":
        find("admit")["slot"] = 1
    elif name == "zero":
        d["a"] = 0
    elif name == "cap":
        assert find("decision", 1)["a"] == 1
        find("decision", 1)["a"] = 3
    elif name == "u":
        d["u"] += 1
    elif name == "deferred":
        find("decision", 1)["deferred"] = ["R0"]
    elif name == "full":
        boundary = find("decision", 1)
        assert boundary["u"] == 0 and boundary["queue"] == ["L"]
        boundary["deferred"] = ["L"]
    elif name == "guard":
        find("decision", 2)["lower"] = 0
    elif name == "counts":
        find("decision", 1)["counts"][0] = True
    elif name == "tie":
        find("decision", 1)["a"] = 6
    elif name == "penalty":
        find("decision", 1)["offers"][-1]["current"]["penalty_us"] = 0
    elif name == "charge":
        find("start")["duration_us"] += 5
    elif name == "J":
        d["offers"][0]["J"] += 1
    elif name == "members":
        find("start")["members"].reverse()
    elif name in ("L", "P"):
        find("start", stage="V")["execution"][name] += 1
    elif name == "target":
        find("target_read")["token"] = "x"
    elif name == "fake":
        rows[0]["admission"]["rule"] = "split"
        for e in rows:
            if e["event"] == "decision":
                e["rule"] = "split"
    elif name == "child":
        move(find("pending", 1), find("pending"))
    elif name == "node":
        rows.insert(rows.index(find("pending")), find("pending").copy())
    elif name == "before_sync":
        move(find("commit"), find("sync"))
    elif name == "siblings":
        move(find("pending", 1), find("pending"))
    elif name == "cross":
        move(find("draft_read", 1), find("pending"))
    else:
        raise ValueError(name)


@pytest.mark.parametrize(
    "change",
    (
        "early enqueue midstep gap duplicate missing fifo slot zero cap u deferred full "
        "guard counts tie penalty charge J members L P target fake child node before_sync siblings cross"
    ).split(),
)
def test_mutation(tmp_path, change):
    from experiments.E009.check import check
    from specsim.e009 import rebuild

    group = (
        "small"
        if change in ("tie", "penalty")
        else "a0"
        if change in ("siblings", "cross", "node")
        else "c1"
        if change in ("cap", "child")
        else "gap"
        if change == "gap"
        else "c4"
    )
    rule = {"cap": 3} if change == "cap" else "fill" if change in ("fake", "full") else "split_guard"
    doc = example(group, rule)
    if change == "full":
        from experiments.E009.generate import member

        doc["cases"][0]["requests"].insert(8, member("ninth", target="abc"))
    cfg, out = prepare(tmp_path, doc)
    path = out / "events.jsonl"
    blocks = [
        list(rows)
        for _, rows in groupby(map(json.loads, path.read_bytes().splitlines()), lambda r: r["case_id"])
    ]
    original = json.dumps(blocks[-1])
    edit(blocks[-1], change)
    assert json.dumps(blocks[-1]) != original
    with path.open("w") as f:
        for block in blocks:
            for i, row in enumerate(block, 1):
                print(json.dumps(dict(row, seq=i)), file=f)
    seal(out, path.name)
    if change in ("siblings", "cross"):
        audit(tmp_path, cfg, out)
        return
    with pytest.raises(ValueError, match="seq|decision"):
        check(cfg, out)
    dest = tmp_path / "bad"
    with pytest.raises(ValueError, match="seq|decision"):
        rebuild(path, dest)
    assert not dest.exists()


@pytest.mark.parametrize(
    "name,field",
    [
        ("requests", "stop_us"),
        ("best", "caps"),
        ("pairs", "valid_n"),
        ("effects", "e2e_us_delta"),
        ("totals", "best_caps"),
        ("admission_requests", "deferred_us"),
        ("decisions", "a"),
        ("admission_quotes", "J"),
        ("members", "status"),
    ],
)
def test_tables(tmp_path, name, field):
    from experiments.E009.check import check

    cfg, out = prepare(tmp_path, matrix()["c4"])
    file = out / (name + ".csv")
    with file.open(newline="") as f:
        rows = list(csv.reader(f))
    rows[1][rows[0].index(field)] = "bad"
    with file.open("w", newline="") as f:
        csv.writer(f).writerows(rows)
    seal(out, file.name)
    with pytest.raises(ValueError, match=name):
        check(cfg, out)


def test_schedule(tmp_path):
    from experiments.E009.check import check

    cfg, out = prepare(tmp_path, example("gap", "fill"))
    doc = json.loads(cfg.read_bytes())
    doc["cases"][0]["requests"][-1]["arrival_us"] = 20
    cfg.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        check(cfg, out)
