import os, shutil, subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import pytest
from experiments.E023.integrity import one, exact
from experiments.E013.work import save
from experiments.E024 import reader, oracle, post as old
from test_e024_a0 import idle_example

ROOT = Path("results/E024")


@pytest.mark.parametrize("side", ["production", "reference"])
@pytest.mark.parametrize("gap", [0, 1, -1, "full", "reverse", "last", "bool", "original"])
def test_chain(tmp_path, side, gap):
    from experiments.E025 import legacy

    for s in range(1, 7):
        d = tmp_path / f"s{s}"
        d.mkdir()
        for k in ("launch", "end"):
            v = one(ROOT / "cpu" / d.name / (k + ".gz"))
            if s == 1 and k == "end" and gap != "original":
                v["end"] = (
                    one(ROOT / "cpu/s2/launch.gz")["start"] - gap
                    if type(gap) == int
                    else True
                    if gap == "bool"
                    else one(ROOT / "cpu/s2/end.gz")["end"] + 1
                )
            if gap == "reverse" and k == "launch" and s == 2:
                v["start"] = 1
            if gap == "last" and s == 6 and k == "end":
                continue
            save(d / (k + ".gz"), [v])
    fn = getattr(legacy, side)
    if gap in [0, 1, "original"]:
        fn(tmp_path)
    else:
        with pytest.raises(ValueError):
            fn(tmp_path)


@pytest.mark.parametrize("side", ["reader", "oracle"])
@pytest.mark.parametrize("case", ["late", "middle", "null", "good", "tail"])
def test_offset(side, case):
    try:
        from experiments.E025 import legacy
    except ImportError:
        fn = (reader if side == "reader" else oracle).inspect_run
    else:
        fn = legacy.inspect if side == "oracle" else reader.inspect_run
    if case in ["good", "tail"]:
        r, args = idle_example(1000)
        if case == "good":
            return fn(r, *args) and None
        r["body"]["idle"].append(None)
        idx = 2
    else:
        z = one(ROOT / "cpu/s1/24001.gz")
        p = next(exact(ROOT / "schedule.gz"))["blocks"][0]
        r = z["runs"][0]
        assert p["order"][0] == ["7716", "H", 0]
        args = (p["order"][0], p, r["uid"], [0, 0, 0], z["den"], False)
        t = r["body"]["end"] + 1 if case == "late" else r["body"]["rounds"][2]["end"]
        r["body"]["idle"] = [None if case == "null" else [t, t + 1]]
        idx = 0
    with pytest.raises(ValueError, match=rf"{r['category']}.*idle\[{idx}\]"):
        fn(r, *args)


def build(p):
    for j in range(4):
        (p / str(j)).write_text(str(j))
    return {"status": "complete", "primary": -1}


@pytest.mark.parametrize("where", ["0", "2", "3", "audit", "summary.json", "rename"])
def test_atomic(tmp_path, monkeypatch, where):
    from experiments.E025 import publication as pub

    dest = tmp_path / "results"

    def fault(*a, **k):
        raise OSError("interrupted " + where)

    real = Path.open
    with monkeypatch.context() as m:
        m.setattr(Path, "open", lambda p, *a, **kw: fault() if p.name == where else real(p, *a, **kw))
        if where == "rename":
            m.setattr(pub, "install", fault)
        r = pub.transact(dest, build, fault if where == "audit" else lambda p: None)
    assert not dest.exists() and r["primary"] is None and r["stage"] and where in r["error"]
    assert pub.transact(dest, build, lambda p: None)["status"] == "complete"
    with pytest.raises(FileExistsError):
        pub.transact(dest, build, lambda p: None)


def test_race(tmp_path):
    from experiments.E025.publication import transact

    def race(i):
        try:
            return transact(tmp_path / "published", build, lambda d: None)["status"]
        except FileExistsError:
            return "conflict"

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(race, range(2))) == ["complete", "conflict"]
    assert len(list((tmp_path / "published").iterdir())) == 5


@pytest.mark.parametrize("formal", [False, True])
def test_post(formal, tmp_path):
    from experiments.E025.legacy import post

    raw = tmp_path.resolve() / "submitted"
    shutil.copytree(ROOT / "cpu", raw)
    p = raw / "s1/end.gz"
    x = one(p)
    x["end"] = one(raw / "s2/end.gz")["end"] + 1
    p.unlink()
    save(p, [x])
    r = post(raw, tmp_path / "out", formal)
    assert r["primary"] is None and r["status"] == "invalid" and not (tmp_path / "out").exists()
    assert ("s1" in r["error"] and "s2" in r["error"]) or (formal and "sealed" in r["error"])


def test_clone(tmp_path):
    from experiments.E025.checkout import clone, BASE, scope

    clone(".", tmp_path / "clean", BASE)
    p = tmp_path / "clean"
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=p)
    assert all(q.stat().st_nlink == 1 for q in (p / ".git/objects").rglob("*") if q.is_file())
    scope(p)
    (p / "reports/E024.md").write_text("wrong")
    with pytest.raises(ValueError):
        scope(p)
