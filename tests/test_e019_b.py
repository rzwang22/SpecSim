from itertools import permutations
import pytest


@pytest.mark.parametrize("domain,count", [("set", 255), ("multiset", 6435), ("move", 56)])
def test_domains(domain, count):
    from experiments.E019.weights import domain_of

    xs = list(domain_of(domain))
    assert len(xs) == len(set(xs)) == count
    assert all(sum(x) == 8 if domain != "set" else 1 <= sum(x) <= 8 for x in xs)


@pytest.mark.parametrize("t,want", [(0, [5, 258, 5]), (750, [15, 412]), (1700, [1, 191])])
def test_count(t, want):
    from experiments.E019.weights import study

    for k, n in zip(["set", "multiset", "move"], want):
        z = study(k, t)
        assert z["reverse"][3] == n
        if (k, t) == ("multiset", 1700):
            assert z["ties"][0] == 1


@pytest.mark.parametrize(
    "bad", [[], [("x", False)], [("x", 0)], [("x", 1), ("x", 1)], [("x", -2)], [("x", 1.0)]]
)
def test_bad(bad):
    from experiments.E019.loss import objective

    u = {"x": {"IT": 0, "L": 1}}
    with pytest.raises(ValueError):
        objective(u, u, bad)


def test_symmetry():
    from experiments.E019.loss import objective

    p = {"x": {"IT": 0, "L": 1}, "y": {"IT": 1, "L": 0}}
    v = {"x": {"IT": 1, "L": 0}, "y": {"IT": 1, "L": 0}}
    a = objective(p, v, {"x": 2, "y": 1})
    for u in permutations([("x", 2), ("y", 1)]):
        assert objective(p, v, u) == a
    assert a["uniform"] == [3, "1", None]
    assert objective(p, v, {"x": 4, "y": 2})["uniform"] == [6, "1", None]


def test_repeat():
    from experiments.E019.weights import perturb

    a = perturb()
    assert len(a) == 96
    assert [
        sum(
            x["delta"] + 11 * 750 > 0
            for x in a
            if not x["recal"] and len(x["reps"]) == 3 and x["block"] == b
        )
        for b in range(18001, 18004)
    ] == [9, 10, 10]
