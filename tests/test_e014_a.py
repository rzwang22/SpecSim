from copy import deepcopy
import pytest


@pytest.mark.parametrize("flow,turns", list(enumerate([13, 15, 13, 14, 13, 13, 13, 13], 1)))
def test_oracle(flow, turns):
    from experiments.E014.bounds import solve, verify

    r = solve(f"S{flow:02}", 4902, "equal")
    assert r["turns"] == turns and r["drain"] == turns * 9902
    verify([r])


def test_increments():
    from experiments.E014.bounds import moves

    assert set(moves((3, 2))) == {(1, 1), (1, 2), (2, 1), (2, 2), (3, 1)}
    assert set(moves((1,))) == {(1,)}


@pytest.mark.parametrize("bad", "gain target admit duration duplicate mask".split())
def test_certificate(bad):
    from experiments.E014.bounds import solve, verify

    r = deepcopy(solve("S02", 4902, "tiered"))
    a = [r]
    step = r["fast"][0]
    if bad == "gain":
        step["gain"][0] += 1
    if bad == "admit":
        step["admit"] += 1
    if bad == "duration":
        step["end"] -= 4902
    if bad == "target":
        step["tokens"][0][0] += 1
    if bad == "duplicate":
        a.append(r)
    if bad == "mask":
        r["on_time"] += 1
    with pytest.raises(ValueError):
        verify(a)
