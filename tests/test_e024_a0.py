"""Exercise the old behavior before the versioned checkers exist."""

from copy import deepcopy
from functools import cache
from pathlib import Path
import os, shutil
import pytest
from experiments.E013.work import save
from experiments.E023 import legacy, audit, oracle, reader, reporting
from experiments.E023.integrity import ROOT, exact, one, Fault

try:
    from experiments.E024.strict import compare_rows, verdict
except ModuleNotFoundError:
    compare_rows, verdict = audit.compare_rows, legacy.verdict


@pytest.mark.parametrize(
    "mode",
    "original copy all tree pid time manifest missing extra directory soft hard root escape".split(),
)
def test_provenance(tmp_path, mode):
    from experiments.E024.strict import historical

    src = ROOT / "cpu"
    if mode == "original":
        assert historical(src)["revision"] == audit.PRE
        return
    folder = tmp_path / "cpu"
    shutil.copytree(src, folder)
    file = folder / "s1/launch.gz"
    if mode == "copy":
        assert historical(folder)["tree"] == audit.TREE
        return
    if mode in ("all", "tree", "pid", "manifest"):
        for f in folder.glob("s*/launch.gz") if mode == "all" else [file]:
            x = one(f)
            if mode == "pid":
                x["pid"] += 100000
            else:
                x["tree"] = "0" * 40
            if mode == "all":
                x["revision"] = "0" * 40
            f.unlink()
            save(f, [x])
        if mode == "manifest":
            (folder / "acquisition.json").write_text("{}")
    if mode == "time":
        raw = bytearray(file.read_bytes())
        raw[4] ^= 1
        file.write_bytes(raw)
        assert one(file) == one(src / "s1/launch.gz")
    if mode in ("soft", "hard", "missing", "directory"):
        file.unlink()
        if mode == "hard":
            other = tmp_path / "outside.gz"
            shutil.copyfile(src / "s1/launch.gz", other)
            os.link(other, file)
        if mode == "soft":
            file.symlink_to((src / "s1/launch.gz").resolve())
        if mode == "directory":
            file.mkdir()
    if mode == "extra":
        (folder / "s1/unplanned").write_text("x")
    if mode == "root":
        folder = tmp_path / "alias"
        folder.symlink_to(src.resolve())
    if mode == "escape":
        folder = folder / ".." / "cpu"
    with pytest.raises(ValueError):
        historical(folder)


@cache
def first():
    p = next(exact(ROOT / "schedule.gz"))["blocks"][0]
    z = one(ROOT / "cpu/s1/23001.gz")
    r = z["runs"][0]
    assert p["order"][0] == ["8527", "I", 0] and r["body"]["idle"] == []
    return r, (p["order"][0], p, r["uid"], [0, 0, 0], z["den"], False)


@pytest.mark.parametrize("side", ["reader", "oracle"])
@pytest.mark.parametrize(
    "change",
    [[], [None], [None, None], [False], [[True, 1]], [[2, 1]], [[0, 0]], [[0, 1], None], [[]], [""]],
)
def test_idle(side, change):
    try:
        from experiments.E024 import reader as prod, oracle as ref
    except ImportError:
        prod, ref = reader, oracle
    r, args = first()
    new = deepcopy(r)
    new["body"]["idle"] = change
    fn = (prod if side == "reader" else ref).inspect_run
    if change:
        with pytest.raises(ValueError, match=r"23001.*8527.*idle\[\d+\]"):
            fn(new, *args)
    else:
        fn(new, *args)


@pytest.mark.parametrize(
    "rows,line",
    [([], 1), ([[1]], 2), ([[1], [2]], 0), ([[1], [2], [3]], 3), ([[0], [2]], 1), ([[1], [9]], 2)],
)
def test_line(tmp_path, rows, line):
    p = tmp_path / "rows.gz"
    save(p, rows)
    if not line:
        compare_rows(p, [[1], [2]])
    else:
        with pytest.raises(Fault) as e:
            compare_rows(p, [[1], [2]])
        assert e.value.line == line and e.value.path == p


@pytest.mark.parametrize("op", ["crc", "tail", "truncated"])
def test_zip(tmp_path, op):
    p = tmp_path / "rows.gz"
    save(p, [[1], [2]])
    a = bytearray(p.read_bytes())
    if op == "crc":
        a[-6] ^= 1
    if op == "tail":
        a.extend(b"\x00")
    if op == "truncated":
        a.pop()
    p.write_bytes(a)
    with pytest.raises(Fault):
        compare_rows(p, [[1], [2]])


@cache
def prices():
    return legacy.records(legacy.OLD / "cpu")


@pytest.mark.parametrize(
    "mode", "list iterator volatile once reuse missing duplicate zero negative bool interrupt".split()
)
def test_once(mode):
    data = prices()

    class Source:
        n = 0

        def __iter__(self):
            self.n += 1
            temp = {}
            if self.n > 1 and mode == "once":
                raise RuntimeError("second pass")
            for i, r in enumerate(data):
                if i == 2 and mode == "interrupt":
                    raise RuntimeError("interrupted")
                temp.clear()
                temp.update(r)
                if self.n > 1 and mode == "volatile" and r["role"] == "H":
                    temp["price"] = 1
                yield temp if mode == "reuse" else temp.copy()

    source = Source()
    rows = data if mode == "list" else iter(data) if mode == "iterator" else source
    if mode == "interrupt":
        with pytest.raises(RuntimeError, match="interrupted"):
            verdict(rows)
        return
    if mode == "missing":
        rows = data[:-1]
    if mode == "duplicate":
        rows = data[64:128] + data[64:]
    if mode in ("bool", "negative"):
        rows = [dict(data[0], price=True if mode == "bool" else -1), *data[1:]]
    if mode in ("bool", "negative", "missing", "duplicate"):
        with pytest.raises(ValueError):
            verdict(rows)
        return
    if mode == "zero":
        rows = [dict(x, price=0) for x in data]
    result = verdict(rows)
    assert str(result["J"]) == ("0" if mode == "zero" else "553771701/16")
    if rows is source:
        assert source.n == 1


def test_pooled():
    assert str(reporting.pooled(exact(ROOT / "prices.gz", 5888))["G"]) == "74062851/16"


def idle_example(den):
    from experiments.E023.entry import Table

    from experiments.E021.live import Timers
    from experiments.E021.past import prompts
    from experiments.E023.collect import attach, add_keys
    from experiments.E023.route import measure
    from experiments.E023.population import mapping
    from itertools import count

    f = "8761"
    cl = Timers(count(10).__next__, None, None)

    def call(s, rows):
        cl.finish(cl.open())
        if s == "D1":
            heads = [len(x) for x in rows]
            pred = [[[1, 200000], [2, 100000]] for x in rows]
        else:
            heads = [len(x["x"]) + len(x["paths"]) for x in rows]
            pred = [[0] * (1 + len(x["paths"])) for x in rows]
        return pred, dict(head=len(rows) * max(heads), total=2, calls=1, forward=1, read=1)

    ids = {i: prompts()[src] for i, src in mapping(f).items()}
    t = {f: "L"}
    row = attach(measure(f, f, 0, den, ids, call, Table(t), cl), "R", [1, 23001, 1, 0])
    add_keys(row)
    return row, ([f, "R", 0], {"tables": {"R": t}}, [1, 23001, 1, 0], [0, None, None], den, False)


@pytest.mark.parametrize("side", ["reader", "oracle"])
@pytest.mark.parametrize("damage", ["valid", "extra", "later", "invalid", "null"])
def test_actual_idle(side, damage):
    try:
        from experiments.E024 import reader as prod, oracle as ref
    except ImportError:
        prod, ref = reader, oracle
    row, args = idle_example(1000)
    idle = row["body"]["idle"]
    assert len(idle) == 2
    fn = (prod if side == "reader" else ref).inspect_run
    if damage == "valid":
        fn(row, *args)
        return
    if damage == "extra":
        idle.append(idle[1].copy())
    if damage == "later":
        idle[1][0] += 10000
    if damage == "invalid":
        idle[1] = [0, 1]
    if damage == "null":
        idle.append(None)
    with pytest.raises(ValueError, match=r"23001.*8761.*idle\[\d+\]"):
        fn(row, *args)
