import pytest
from fractions import Fraction as Q
from copy import deepcopy


@pytest.mark.parametrize("h,g", [(95, 5), (100, 0), (110, -10)])
def test_pool(h, g):
    from experiments.E023.analysis import pool

    x = pool([[110, 90, h, 105], [90, 110, h, 105]])
    assert x["G"] == g and x["within"] == g - 10 and x["fixed"] == ["I", "L"]
    assert x["J"] == Q(105 - h, 2) and x["relative"] == Q(g, 100)
    assert pool([[0, 0, 1, 2]])["relative"] is None


@pytest.mark.parametrize("bad", [[], [[True, 1, 2, 3]], [[0, 0, -1, 1]], [[0, 0, 0]]])
def test_domain(bad):
    from experiments.E023.analysis import pool

    with pytest.raises(ValueError):
        pool(bad)


def test_stronger():
    from experiments.E023.analysis import mechanisms

    x = mechanisms(
        {"x": [45, 60, 50, 56], "y": [60, 45, 50, 56]}, {"x": "IT", "y": "L"}, {"x": 1, "y": 2}
    )
    assert x["G"] == 5 and x["G_count"] == -10 and x["G_comb"] == 15
    assert x["D"] == 15 and x["G"] - x["G_comb"] == -10 and x["J"] == 6
    assert x["H_residual"] == 10 and x["R_residual"] == -8
    assert x["J"] - x["D"] == Q(x["R_residual"] - x["H_residual"], 2)


def test_conflict():
    from experiments.E023.analysis import direction

    assert [direction(x, y) for x, y in [(10, 1), (-2, -3), (8, -2), (-2, 0), (0, 3)]] == [
        "hit",
        "hit",
        "miss",
        "tie",
        "miss",
    ]
    assert direction(10 - 2, 1 - 3) == "miss"


@pytest.mark.parametrize(
    "k", ["G", "J", "D", "G_count", "G_comb", "key", "selection", "visited", "output", "q", "id", "ppm"]
)
def test_limits(k):
    from experiments.E023.analysis import gate

    ok = dict.fromkeys(("G", "J", "D", "G_count", "G_comb"), 1)
    assert gate(ok, {}) == ("complete", True)
    if k in ok:
        ok[k] = 0
        assert gate(ok, {}) == ("complete", False)
    else:
        assert gate(ok, {k: 2}) == (
            "incomparable" if k in ("visited", "output") else "complete",
            k == "ppm",
        )


def test_swap():
    from experiments.E023.analysis import swap

    assert swap([100, 95, 92, 112], "I", -16 * 10) == -2
    assert swap([100, 95, 92, 112], "R", 500) == 3


@pytest.mark.parametrize(
    "why", ["move", "mirror", "bool", "role", "missing", "duplicate", "label", "old"]
)
def test_table(why):
    from experiments.E023.analysis import primary
    from experiments.E023.integrity import identity
    from experiments.E023.plan import build

    rows = [
        dict(identity("E023", s["session"], p, j, *tag), price=1)
        for s in build()
        for p in s["blocks"]
        for j, tag in enumerate(p["order"])
    ]
    assert primary(rows)["G"] == 0
    if why == "move":
        rows[:184] = rows[184:368]
    if why == "mirror":
        rows[0]["mirror"] = 1
    if why == "bool":
        rows[0]["price"] = True
    if why == "role":
        rows[0]["role"] = "Q"
    if why == "missing":
        rows.pop()
    if why == "duplicate":
        rows.append(rows[-1])
    if why == "label":
        rows[0]["flow"] = "0000"
    if why == "old":
        rows[0]["version"] = "E022"
    with pytest.raises(ValueError):
        primary(rows)


def test_physical_contract():
    from experiments.E023.post import forecast, physical
    from experiments.E023.population import run

    keys, ids = forecast("8561", "L")
    assert len(keys) == 32 and len(ids) == 16 and all(ids[:15]) and ids[15] == []
    assert [k for j, s, k in keys if s == "V"] == [
        v["key"] for v in run("8561", "L", "cost")[1]["rounds"]
    ]


def test_closure():
    from experiments.E023.analysis import detail
    from experiments.E023.plan import build, population
    from experiments.E023.integrity import identity

    steps = {(f, a): dict(D1=[2], V=[3], other=[4]) for f in population() for a in "ILHR"}
    rows = [
        dict(identity("E023", s["session"], p, j, *tag), price=9)
        for s in build()
        for p in s["blocks"]
        for j, tag in enumerate(p["order"])
    ]
    z = detail(rows, {f: [1] for f in population()}, steps, {})
    assert z["main"]["G"] == 0 and not z["main"]["increment"]
    assert z["shifts"]["P"]["G"] == 32965 and z["shifts"]["P"]["D"] == 42943
    assert z["shifts"]["P"]["G_count"] == 32519
    assert sum(k["exposure"] for k in z["omit_source"].values()) == 368
