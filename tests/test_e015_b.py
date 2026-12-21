import pytest
from fractions import Fraction
from itertools import product


def test_enumerate():
    from experiments.E015.bounds import optimize, envelope

    def menu(k):
        if k < 3:
            for m, c in zip("AS", (5, 8) if k < 2 else (9, 4)):
                yield (m, ()), k + 1, c

    out = optimize(0, menu, 3)
    for s in range(3):
        seq = [p for p in product("AS", repeat=3) if sum(a != b for a, b in zip(p, p[1:])) == s]
        assert out["B"][s] == min(
            sum((5 if a == "A" else 8) if j < 2 else (9 if a == "A" else 4) for j, a in enumerate(p))
            for p in seq
        )
    assert out["threshold"] == "5" and envelope(out, 5)["ties"] == [0, 1]


def test_drop():
    from experiments.E015.inputs import rate

    assert [rate().bill((16,), (i,)).ticks for i in (1, 2)] == [4989, 4864]


@pytest.mark.parametrize(
    "domain,flow,tau,val", [("R", "S08", 37, 121596), ("R", "S08", 38, 121598), ("J", "S02", 0, 126320)]
)
def test_anchor(domain, flow, tau, val):
    from experiments.E015.bounds import certificate, envelope, witness

    c = certificate(domain, flow, 4902)
    w = envelope(c, tau)
    assert w["ticks"] == val
    if flow == "S08":
        assert Fraction(c["threshold"]) == Fraction(75, 2)
        assert w["s"] == (4 if tau == 37 else 0)
    assert witness(c, tau, None)["drain"] == val


def test_scope():
    from experiments.E015.bounds import certificate

    assert 4 * 4711 < 20000 < 4 * 6137
    with pytest.raises(ValueError):
        certificate("R", "S01", 2000, arrivals=(0, 0, 6000, 20000))


@pytest.mark.parametrize("items", [[], [{}], [{}, {}]])
def test_full(items):
    from experiments.E015.bounds import full

    with pytest.raises(ValueError):
        full(items)
