import pytest
from fractions import Fraction


@pytest.mark.parametrize(
    "tau,expected",
    [(0, [-10590, -7797, -6899, -7068]), (750, [-2340, 453, 1351, 1182]), (1700, [-588, 94, 438, 226])],
)
def test_anchor(tau, expected):
    from experiments.E019.engine import trial, old_prices
    from experiments.E018.event_check import inspect

    actual = []
    for b in (0, 18001, 18002, 18003):
        ledger = {}
        total = 0
        for i in [8] if tau == 1700 else range(1, 9):
            for r in ("IT", "L"):
                raw, x = trial(f"S0{i}", r, b, tau, old_prices().get(b))
                assert x == inspect(raw, ledger)
                assert x["busy"]["W"] == x["switches"] * tau
                total += x["ticks"] * (1 if r == "IT" else -1)
        actual.append(total)
    assert actual == expected


@pytest.mark.parametrize(
    "p,want",
    [(Fraction(1, 2), [0, 1]), (Fraction(1), [0, 1, 2]), (Fraction(-2), []), (Fraction(0), [0, 1])],
)
def test_edges(p, want):
    from experiments.E019.old import neighbors

    assert neighbors(p) == want


def test_tie():
    from experiments.E019.loss import objective

    u = {"x": {"IT": 5, "L": 5, "A": 10}}
    v = {"x": {"IT": 4, "L": 6, "A": 8}}
    m = objective(u, v, {"x": 1})
    assert m["choice"] == "L" and m["ties"] == ["L", "IT"] and m["uniform"] == [2, "2", "1/2"]


def test_space():
    from experiments.E019.loss import objective

    p = {"x": {"IT": 5, "L": 3}, "y": {"IT": 5, "L": 20}}
    v = {"x": {"IT": 10, "L": 3}, "y": {"IT": 5, "L": 6}}
    z = objective(p, v, {"x": 1, "y": 1})
    assert [z[a][0] for a in ("uniform", "individual", "space", "total")] == [6, 0, 1, 7]


def test_order():
    from experiments.E019.loss import objective

    u = {"x": {"IT": 1, "L": 1, "A": 1}}
    assert objective(u, u, {"x": 1})["choice"] == "A"


def test_tier():
    from experiments.E019.engine import trial

    a, b = [trial("S01", "IT", 0, 750, None, tier=t)[0] for t in (False, True)]
    for x in (a, b):
        for e in x["events"]:
            for k in ["first_budget_us", "period_us"]:
                e.pop(k, None)
    assert a == b
