import pytest


@pytest.mark.parametrize(
    "change",
    [
        "swap",
        "majority",
        "divisor",
        "repeat",
        "tie",
        "reverse",
        "missing",
        "block",
        "space",
        "discard",
        "forecast",
    ],
)
def test_objectives(change):
    from experiments.E019.checks import objective_check, stable
    from experiments.E019.loss import objective

    u = {
        "a": {"A": 30, "IT": 9, "L": 2},
        "b": {"A": 31, "IT": 1, "L": 9},
        "c": {"A": 33, "IT": 1, "L": 2},
    }
    v = {
        "a": {"A": 30, "IT": 12, "L": 1},
        "b": {"A": 31, "IT": 2, "L": 4},
        "c": {"A": 33, "IT": 3, "L": 4},
    }
    w = {"a": 2, "b": 2, "c": 1}
    if change == "tie":
        u["a"]["IT"] = 10
        u["c"]["IT"] = 2
    z = objective(u, v, w)
    objective_check(u, v, w, z)
    if change == "discard":
        assert stable([1, -1, 1]) == "uncertain" and stable([0, 0, 0]) == "tie"
        with pytest.raises(ValueError):
            stable([1, 1])
        return
    if change == "swap":
        z["individual"], z["uniform"] = z["uniform"], z["individual"]
    if change == "majority":
        z["optimal"] = ["IT"]
    if change == "divisor":
        z["uniform"][1] = "1/99"
    if change == "repeat":
        w["a"] = 1
    if change == "tie":
        z["choice"] = "IT"
    if change == "reverse":
        u, v = v, u
    if change == "missing":
        v["a"].pop("A")
    if change == "block":
        v["c"]["IT"] += 1
    if change == "space":
        z["space"][0] += 2
    if change == "forecast":
        z["P"]["A"] += 1
    with pytest.raises(ValueError):
        objective_check(u, v, w, z)


@pytest.mark.parametrize("mutation", ["noW", "future", "registered", "price", "key", "arm", "bound"])
def test_inputs(mutation):
    from experiments.E019.reference import verify
    from experiments.E019.engine import trial, label

    raw, z = trial("N01", "IT", 0, 750, None)
    n = label("N01", "IT", 0, 750)
    assert verify(n, raw, None) == z
    e = raw["events"]
    if mutation == "noW":
        e.remove(next(a for a in e if a["event"] == "start" and a["stage"] == "W"))
    if mutation == "future":
        next(a for a in e if a["event"] == "begin")["private_target"] = "a"
    if mutation == "registered":
        raw["registrations"].pop()
    if mutation == "price":
        next(a for a in e if a["event"] == "start")["charged"] += 1
    if mutation == "key":
        next(a for a in e if a["event"] == "start")["physical_key"] = "same shape"
    if mutation == "arm":
        n = label("N01", "A", 0, 750)
    if mutation == "bound":
        next(a for a in e if a["event"] == "arrival")["period_us"] += 1
    with pytest.raises(ValueError):
        verify(n, raw, None)


@pytest.mark.parametrize(
    "kind",
    [
        "shape",
        "cal",
        "copy",
        "order",
        "prediction",
        "arm",
        "score",
        "eos",
        "at",
        "end",
        "sample",
        "mix",
    ],
)
def test_independent(kind):
    from experiments.E019.cpu import validate, trace
    from experiments.E019.bench import load, work
    from experiments.E019.engine import ROOT
    from experiments.E013.work import read

    w = work()
    r = load()
    p = read(ROOT / "prediction.gz")
    c = read(ROOT / "trace.gz")
    if kind == "shape":
        next(iter(w["keys"].values()))[2][0][0][0] += 1
    if kind == "cal":
        w["cal"].popitem()
    if kind == "copy":
        w["copies"].popitem()
    if kind == "order":
        w["order"][0][2].reverse()
    if kind == "prediction":
        p[0][3][0]["choice"] = "A"
    if kind == "arm":
        p[0][2].pop()
    if kind == "score":
        c[0]["draft"][0]["edges"][0]["u"] += 1
    if kind == "eos":
        c[0]["tokens"][0] = 0
    if kind == "at":
        r["records"][1]["at"] = r["records"][0]["done"] - 1
    if kind == "end":
        r["records"][-1]["done"] = 0
    if kind == "sample":
        r["records"].pop()
    if kind == "mix":
        r["records"][0]["block"] = 19002
    with pytest.raises(ValueError):
        trace(c)
        validate(w, p, r)


def test_reordered():
    from experiments.E019.cpu import clock
    from experiments.E019.bench import load, work, actual

    r = load()
    r["records"][1]["at"] = r["records"][0]["done"]
    r["records"].reverse()
    assert clock(work(), r) == actual()


def test_release_one():
    from experiments.E019.reference import verify
    from experiments.E019.engine import trial, label, starts
    from experiments.E019.bench import actual

    m = actual()[19001]["ticks"].copy()

    def execute():
        raw, _ = trial("N01", "IT", 19001, 750, m)
        verify(label("N01", "IT", 19001, 750), raw, m)
        return starts(raw)

    a = execute()
    m[a[0][2]] += 1
    z = execute()
    assert z[0][-1] == a[0][-1] + 1 and z[1][-2] == a[1][-2] + 1
