import pytest
from experiments.E014.fit import TRAIN, HOLD


def test_choose():
    from experiments.E015.training import choose

    assert choose({3: 1, 8: 1, 16: 1, 0: 3}) == (8, 3, 1)


@pytest.mark.parametrize(
    "d,w,t,n,split,value",
    [
        (2000, 118, 0, 0, HOLD, 474585),
        (3000, 68, 0, 18, HOLD, 534482),
        (3000, 68, 67, 15, TRAIN, 516422),
        (3000, 68, 68, 15, TRAIN, 516437),
        (4902, 0, 0, 0, TRAIN, 516434),
    ],
)
def test_deploy(d, w, t, n, split, value):
    from experiments.E015.matrix import evaluate

    rows = [evaluate((0, d, "equal", f, t, "mask"), w, None) for f in split]
    assert sum(x["switches"] for x in rows) == n and sum(x["drain"] for x in rows) == value
    for r in rows:
        assert r["drain"] == sum(r["busy"].values()) and len(r["people"]) == 4
        if d == 2000:
            assert set(r["modes"]) == {"S"}


def test_groups():
    from experiments.E015.matrix import cases

    keys = list(cases())
    assert len(set(keys)) == len(keys) == 1096
    assert sum(k[0] == 0 for k in keys) == 1024


@pytest.mark.parametrize("num,den,want", [(3, 0, None), (-4, 7, "-4/7"), (0, 7, "0")])
def test_ratio(num, den, want):
    from experiments.E015.matrix import ratio

    assert ratio(num, den) == want
