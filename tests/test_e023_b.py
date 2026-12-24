import pytest
from copy import deepcopy
from experiments.E023.entry import Table
from experiments.E023.probe import hide
from experiments.E023.integrity import ROOT, exact
from experiments.E023.population import config
from specsim.priced import execute


def test_predict():
    from experiments.E023.plan import forecast

    m = forecast()
    assert m["totals"] == {
        "I": [1277, 1553, 10676507],
        "L": [1461, 1461, 10656551],
        "H": [1369, 1507, 10623586],
        "R": [1369, 1507, 10709472],
    }
    assert m["calls"] == 184064
    assert m["count_gain"] == 32519
    assert m["by_count"] == [[18, 13, -16786], [67, 30, -3616], [7, 3, 446]]


@pytest.mark.parametrize(
    "op", "ok seed calibration panel slot role alias warm duplicate reverse".split()
)
def test_orders(op):
    from experiments.E023.plan import build
    from experiments.E023.order import validate

    s = deepcopy(build())
    a = s[0]["blocks"][0]
    if op == "seed":
        a["seed"] = 23002
    if op == "calibration":
        a["cal"][1].reverse()
    if op == "panel":
        a["order"][0][0] = a["order"][8][0]
    if op == "slot":
        a["order"][1:3] = a["order"][1:3][::-1]
    if op == "role":
        a["tables"]["H"]["8761"] = "L"
    if op == "alias":
        a["tables"]["R"] = a["tables"]["H"]
    if op == "warm":
        s[2]["warm"].reverse()
    if op == "duplicate":
        s[1] = s[0]
    if op == "reverse":
        a["order"][4:8] = a["order"][:4]
    if op == "ok":
        validate(s)
        assert sum(len(x["order"]) for p in s for x in p["blocks"]) == 5888
    else:
        with pytest.raises(ValueError):
            validate(s)


@pytest.mark.parametrize("rule,lag", [("IT", 0), ("L", 0), ("IT", 6000), ("L", 11000)])
def test_entry(rule, lag):
    from experiments.E023.route import measure
    from experiments.E021.live import Timers

    class T:
        tick = 100

        def __call__(self):
            return self.tick

    t = T()

    def pick(label, read):
        t.tick += lag
        return read(label)

    def call(stage, rows):
        t.tick += 1
        if stage == "D1":
            return [[(1, 200000), (2, 100000)] for row in rows], {}
        return [[0] * (1 + len(row["paths"])) for row in rows], {}

    r = measure(
        "8561",
        "8561",
        0,
        5,
        {f"8561{c}": [2] for c in "ABCD"},
        call,
        Table({"8561": rule}),
        Timers(t, t, t),
        pick,
    )
    assert r["body"]["rounds"][0]["mode"] == ("A" if rule == "IT" else "L")
    assert r["entry"] == [100, 100 + lag]
    assert r["body"]["seen"]["8561A"] == 100 + lag
    assert list(r["body"]["tokens"].values()) == [[0]] * 4
    assert r["body"]["rounds"][0]["slots"] == ["8561A", "8561B"]
    assert r["lookups"] == r["attempts"] == 1 and r["denied"] == 0


@pytest.mark.parametrize("which", ["sim", "cpu"])
@pytest.mark.parametrize("failed", ["8561", "8761"])
def test_bad_read(which, failed):
    from experiments.E023.route import simulate, measure
    from experiments.E021.live import Timers

    t = Table({"8561": "L", "8761": "IT"})
    with pytest.raises(ValueError):
        if which == "sim":
            simulate("8561", "8561", "bad", t, hide(failed))
        else:
            measure("8561", "8561", 0, 5, {}, None, t, Timers(), hide(failed))


def test_force():
    from experiments.E023.route import intervention

    result = intervention()
    assert result[0] == "target_read" and result[1] == "8561D"


def test_same():
    from experiments.E023.route import simulate

    t = Table({"8561": "L", "other": "L", "8761": "IT"})
    x = simulate("8561", "8561", "a", t)
    y = simulate("8561", "other", "a", t)
    assert x[1:] == y[1:] and x[0] != y[0]
    assert simulate("8561", "8761", "a", t)[2]["d"] == 14


def test_gap():
    x = config("8561", "L", "missing")
    del x["source"].first["8561A", ""]
    log = execute(**x)["events"]
    assert not log[-1]["covered"] and any(r["event"] == "gap" for r in log)
