import pytest, importlib
from copy import deepcopy
from functools import cache
from experiments.E022.probe import OLD, copy, selector, dummy, legacy
from experiments.evidence import read, decode


@cache
def sample():
    return read(OLD / "s1/21001.gz")[0]


@cache
def layout():
    return decode(open_plan())["sessions"][0]["blocks"][0]


def open_plan():
    from pathlib import Path

    return Path("experiments/E021/plan.json").read_text()


@pytest.mark.parametrize("tag", ["early", "made_up", "idle", "clock", "machine"])
def test_old_copy(tmp_path, tag):
    folder = copy(tmp_path, tag)
    try:
        from experiments.E022.compat import assess
    except ModuleNotFoundError:
        from experiments.E021.post import assess as old

        def assess(p, formal):
            return old(p, "E021", formal)

    assert assess(folder, True)["status"] == "invalid"
    assert assess(folder, False)["status"] == ("comparable" if tag == "early" else "invalid")


@pytest.mark.parametrize("kind", ["sim", "cpu"])
@pytest.mark.parametrize("count", [0, 1, 2])
def test_observe(kind, count):
    try:
        from experiments.E022.entry import simulate, measure, Table
    except ModuleNotFoundError:
        actual, reported = legacy(kind, count)
        assert actual == reported
        return
    from experiments.E021.live import Timers

    t = Table(dict.fromkeys([f"N0{n}" for n in range(1, 9)], "IT"))
    tick = iter(range(10, 10000)).__next__

    def do():
        if kind == "sim":
            return simulate("N01", "N01", "test", t, selector(count))[0]
        return measure(
            "N01",
            "N01",
            0,
            1,
            {"N01" + s: [1] for s in "ABCD"},
            dummy,
            t,
            Timers(tick, tick, tick),
            selector(count),
        )

    if count == 1:
        rec = do()
        assert rec["reads"] == [["N01", "IT"]] and rec["lookups"] == 1
    else:
        with pytest.raises(ValueError):
            do()


@pytest.mark.parametrize("op", ["bypass", "late", "double", "foreign", "wrong", "immutable"])
def test_lock(op):
    from experiments.E022.entry import Table, bind

    t = Table(dict.fromkeys([f"N0{n}" for n in range(1, 9)], "IT"))
    stored = []

    def pick(f, read):
        stored.append(read)
        if op == "bypass":
            return "IT"
        if op == "double":
            read(f)
        rule = read("N02" if op == "foreign" else f)
        return "L" if op == "wrong" else rule

    if op == "immutable":
        with pytest.raises(TypeError):
            t.data["N01"] = "L"
    elif op == "late":
        _, r = bind("N01", t, lambda: 0, pick)
        assert r["entry"] == [0, 0]
        with pytest.raises(ValueError):
            stored[0]("N01")
    else:
        with pytest.raises(ValueError):
            bind("N01", t, lambda: 1, pick)


def checker(which):
    return importlib.import_module("experiments.E022." + which)


@pytest.mark.parametrize("which", ["reader", "oracle"])
@pytest.mark.parametrize(
    "n,k,frozen,ok",
    [
        (0, 0, False, True),
        (424, 0, False, True),
        (424, 0, True, False),
        (425, 0, False, True),
        (425, 0, True, True),
        (425, 1, True, True),
        (425, 63, True, True),
        (425, 64, True, False),
        (0, 1, False, False),
        (425, 1, False, False),
    ],
)
def test_partial(which, n, k, frozen, ok):
    m = checker(which)
    z = deepcopy(sample())
    z.update(cal=z["cal"][:n], runs=z["runs"][:k], error="OSError", stopped=z["runs"][-1]["window"][-1])
    if not frozen:
        del z["den"], z["freeze"]
    for r in z["runs"]:
        del r["keys"], r["elapsed"]
    if ok:
        assert m.prefix(z, layout(), [0, 0, 0])[0] == z["stopped"]
    else:
        with pytest.raises(ValueError):
            m.prefix(z, layout(), [0, 0, 0])


@pytest.mark.parametrize("which", ["reader", "oracle"])
@pytest.mark.parametrize(
    "bad",
    "gap swap den stop freeze wrong reason raw answer key elapsed idle attempts rep calls empty extra truncated attach spill".split(),
)
def test_reject(which, bad):
    m = checker(which)
    z = deepcopy(sample())
    z.update(runs=z["runs"][:2], error="OSError", stopped=z["runs"][2]["window"][0])
    x, y = z["runs"]
    if bad == "gap":
        del z["cal"][0]
    if bad == "swap":
        z["runs"].reverse()
    if bad == "den":
        z["den"] += 1
    if bad == "stop":
        z["stopped"] = y["body"]["origin"]
    if bad == "freeze":
        z["freeze"] = x["body"]["rounds"][0]["commit"]
    if bad == "wrong":
        z["seed"] += 1
    if bad == "reason":
        z["error"] = "TimeoutError"
    if bad == "raw":
        z["cal"][13][5]["calls"] = True
    if bad == "answer":
        z["cal"][6][4][0][0] += 1
    if bad == "key":
        x["keys"][0][2] = ""
    if bad == "elapsed":
        y["elapsed"] += 1
    if bad == "idle":
        x["body"]["idle"] = ""
    if bad == "attempts":
        z["attempt"] = True
    if bad == "rep":
        x["body"]["rep"] = False
    if bad == "calls":
        x["lookups"] = True
    if bad == "empty":
        z["runs"] = {}
    if bad == "extra":
        z["debug"] = True
    if bad == "truncated":
        del y["body"]["rounds"][0]["v"]["pred"]
    if bad == "attach":
        del x["keys"]
    if bad == "spill":
        x["entry"][1] = x["body"]["end"]
    with pytest.raises(ValueError):
        m.prefix(z, layout(), [0, 0, 0])


@pytest.mark.parametrize("which", ["reader", "oracle"])
@pytest.mark.parametrize(
    "op", "ok no_clock bool fake backwards extra machine version invalid null empty".split()
)
def test_profile(which, op):
    m = checker(which)
    env = read(OLD / "s1/env.gz")[0]
    pr = read(OLD / "s1/launch.gz")[0]["profile"]
    spec = pr["clocks"]["thread_time"]
    if op == "machine":
        env["machine"] = None
    if op == "version":
        env["versions"]["torch"] = None
    if op == "bool":
        spec["resolution"] = True
    if op == "invalid":
        spec["resolution"] = float("inf")
    if op == "extra":
        spec["name"] = "unknown"
    if op == "null":
        pr["clocks"]["perf_counter"] = None
    if op == "empty":
        pr["empty"] = {}
    if op == "backwards":
        pr["empty"][1][0] = 1
    if op in ("fake", "no_clock"):
        pr["clocks"]["thread_time"] = None
    if op == "no_clock":
        for r in pr["empty"]:
            r[1] = r[4] = None
    if op in ("ok", "no_clock"):
        m.profile(pr, env, 0)
    else:
        with pytest.raises(ValueError):
            m.profile(pr, env, 0)


@pytest.mark.parametrize("bad", ['{"a":0,"a":1}', '[{"x":1,"x":1}]', "Infinity", "NaN", "1e310"])
def test_raw(bad):
    with pytest.raises(ValueError):
        decode(bad)


def test_independent(monkeypatch):
    from experiments.E022 import reader, oracle

    z = deepcopy(sample())
    z.update(runs=z["runs"][:1], error="OSError", stopped=z["runs"][1]["window"][0])
    monkeypatch.setattr(reader, "inspect_run", lambda *a, **k: ([0, 0, 0], {}))
    z["runs"][0]["body"]["rounds"][0]["slots"].reverse()
    reader.prefix(z, layout(), [0, 0, 0])
    with pytest.raises(ValueError, match="slot"):
        oracle.prefix(z, layout(), [0, 0, 0])
