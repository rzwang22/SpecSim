import pytest


def test_scope():
    from experiments.E018.matrix import domain, boxes
    from collections import Counter

    a = list(domain())
    assert len(set(k for _, k in a)) == len(a) == 800
    assert Counter(g for g, k in a) == dict(
        anchor=384, inside=32, control=24, split=40, arrival=128, mix=192
    )
    assert sum(len(v) for _, v in boxes()) == 80


@pytest.mark.parametrize(
    "d,t,expected",
    [
        (718, 0, [176, 4435, 24226]),
        (719, 0, [885, 4408, 24919]),
        (814, 0, [30, 1843, 22544]),
        (1469, 0, [-5865, -15842, 6169]),
        (1715, 0, [-8079, -22484, 19]),
        (1716, 0, [-8088, -22511, -6]),
        (1994, 0, [-10590, -30017, -6956]),
        (1994, 198, [-8412, -26849, -26]),
        (1994, 199, [-8401, -26833, 9]),
        (1994, 500, [-5090, -22017, 10544]),
    ],
)
def test_anchor(d, t, expected):
    from experiments.E018.matrix import trial, key, vector

    z = []
    for n in range(1, 9):
        x, y = [vector(trial(key(f"S0{n}", r, d, d, t))[1]) for r in ("IT", "L")]
        z.append([a - b for a, b in zip(x, y)])
    assert list(map(sum, zip(*z)))[:3] == expected
    if (d, t) == (1994, 0):
        assert sum(row[0] for i, row in enumerate(z) if i != 4) == 1428
        assert sum(z[i][0] for i in [1, 2, 6, 7]) == -3265


@pytest.mark.parametrize("r", [0, 1, 2, 3])
def test_mix(r):
    from experiments.E018.matrix import trial, key

    ids = []
    for n in range(1, 9):
        x, y = trial(key(f"S0{n}", "L", 1994, 1994, 0, rotation=r))
        ids.extend(y["sources"].values())
        assert all(i[-1] == v[-1] for i, v in y["sources"].items())
        if r == 0:
            assert all(i == v for i, v in y["sources"].items())
    assert len(set(ids)) == len(ids) == 32


def test_three():
    from experiments.E018.matrix import hand

    assert [(a, b) for a, b, _ in hand()] == [(11846, 21823), (11847, 16949), (11848, 16951)]


def test_factor():
    from experiments.E018.matrix import key, trial, factor, vector

    data = [
        vector(trial(key("S02", "L", q, e, 0))[1])
        for q, e in [(718, 718), (719, 718), (718, 719), (719, 719)]
    ]
    a, b, c = factor(data)
    assert [a[0], b[0], c[0]] == [-4422, 18, -1]
