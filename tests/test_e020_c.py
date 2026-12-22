import pytest
from fractions import Fraction


class Clock:
    def __init__(self):
        self.now = 500

    def __call__(self):
        self.now += 1
        return self.now


@pytest.mark.parametrize("a", ["A", "L", "IT"])
@pytest.mark.parametrize("eos", [True, False])
def test_fake(a, eos):
    from experiments.E020.wall import flow, parts

    clock = Clock()

    def call(k, batch):
        clock.now += 10
        ans = (
            [[(1, 600000), (2, 300000)] for r in batch]
            if k == "D1"
            else [[0 if eos else 1] * (1 + len(r["paths"])) for r in batch]
        )
        return ans, dict(total=10, read=2, forward=7, calls=1, head=1)

    x = flow("N01", a, 0, 5, {"N01" + c: [3] for c in "ABCD"}, call, clock)
    assert x["origin"] == 501 and x["end"] == clock.now
    p = parts(x)
    assert p["T"] == sum(p[k] for k in ["D1", "V", "build", "select", "residual"])
    assert p["V"] == 10 * len(x["rounds"]) and (p["D1"] == 0 if a == "A" else p["D1"] >= 0)
    assert x["seen"]["N01C"] >= 507 and x["seen"]["N01D"] >= 512
    assert x["delivery"]["N01A"][0] == x["delivery"]["N01B"][0]
    assert all(y == ([0] if eos else [1] * 12) for y in x["tokens"].values())


@pytest.mark.parametrize("at,ok", [(6, False), (7, True), (8, True)])
def test_exact(at, ok):
    from experiments.E020.wall import due

    assert due(at, 5001, 6) is ok


@pytest.mark.parametrize("t,expected", [(14000, []), (14001, [1])])
def test_observation(t, expected):
    from experiments.E020.analysis import missed

    assert missed([t, 20000], 14000, 6000) == expected


def test_signed():
    from experiments.E020.analysis import score

    v = score([[5, 7], [8, 10]], [[10, 12], [20, 17]], ["L", "IT"])
    assert [v[k] for k in ("uniform", "local", "oracle", "delta", "error", "mae")] == [
        1,
        3,
        2,
        -1,
        5,
        Fraction(5, 2),
    ]


def test_tie():
    from experiments.E020.analysis import score

    v = score([[0, 0, 0]], [[0, 0, 0]], ["A", "L", "IT"])
    assert v["optimal"] == ["A", "L", "IT"] and v["pick"] == "A" and v["relative"] is None


def test_invalid_order():
    from experiments.E020.wall import parts

    with pytest.raises(ValueError):
        parts(dict(origin=10, end=9, rounds=[], idle=[]))


def test_schedule():
    from experiments.E020.plan import make

    p = make()
    assert [v["seed"] for v in p["blocks"]] == [20001, 20002, 20003]
    for v in p["blocks"]:
        assert len(v["order"]) == 48 and len(v["cal"]) == 5 and len(set(v["cal"][0])) == 85
        assert v["order"][0][1] == v["order"][5][1]
