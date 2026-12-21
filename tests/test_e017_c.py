import pytest
from collections import Counter


def test_scope():
    from experiments.E017.matrix import domain

    rows = list(domain())
    assert len({k for group, k in rows}) == 2264
    assert Counter(group for group, k in rows) == dict(main=1344, block=168, edge=80, jitter=672)


@pytest.mark.parametrize(
    "r,total,tt,peak,response,eq,ti,changes",
    [
        ("A", 127002.75, 32464.75, 67715, 91138.75, 16, 8, 0),
        ("L", 117948, 31500.625, 71481, 81250.34375, 16, 9, 0),
        ("I", 117372, 30562.59375, 63770, 81219.90625, 16, 8, 8),
        ("T", 117200.25, 31500.625, 71481, 81001.09375, 16, 9, 3),
        ("IT", 116624.25, 30562.59375, 63770, 81032.96875, 16, 8, 11),
        ("C", 117462.875, 29579.875, 66393, 81724.875, 16, 8, 28),
        ("CT", 116964.375, 29579.875, 66393, 81537.9375, 16, 8, 30),
    ],
)
def test_preview(r, total, tt, peak, response, eq, ti, changes):
    from experiments.E017.matrix import trial

    for g, n in zip(["equal", "tiered"], [eq, ti]):
        stats = [trial(("orig", "4902", 0, f"S0{i}", g, r))[1] for i in range(1, 9)]
        people = [p for x in stats for p in x["people"].values()]
        assert sum(x["ticks"] for x in stats) == 8 * total
        assert sum(x["switches"] for x in stats) == changes
        assert sum(p["ttft"] for p in people) == 32 * tt
        assert max(p["ttft"] for p in people) == peak
        assert sum(p["response"] for p in people) == 32 * response
        assert sum(p["state"] == "pass" for p in people) == n
        assert all(p["ttft"] == p["wait"] + p["service"] for p in people)


@pytest.mark.parametrize("tau", [652, 653, 654, 962, 963])
def test_integer(tau):
    from experiments.E017.matrix import trial

    delta = [
        sum(
            sign * trial(("orig", "4902", tau, f"S0{i}", "equal", r))[1]["ticks"]
            for sign, r in [(1, "IT"), (-1, "L")]
        )
        for i in range(1, 9)
    ]
    assert sum(delta) == 11 * tau - 10590
    assert sum(delta[i - 1] for i in [2, 3, 7, 8]) == 5 * tau - 3265


@pytest.mark.parametrize(
    "f,p,i,j,expected",
    [("S05", "4902", "A", 2, [6971, 11948]), ("S02", "shape", "B", 9, [62144, 60219])],
)
def test_cross(f, p, i, j, expected):
    from experiments.E017.matrix import trial

    assert [
        trial(("orig", p, 0, f, "equal", r))[1]["people"][f + i]["delivery"][j - 1] for r in ("L", "IT")
    ] == expected


def test_one_reversal():
    from experiments.E017.matrix import trial

    k = ("orig", "4902", 0, "S05", "equal", "IT")
    raw, x = trial(k)
    rev, y = trial(k, next(e for e in raw["events"] if e["event"] == "begin"))
    assert x["ticks"] == 118820
    assert y["actions"].startswith("LL")
    assert sum(e["event"] == "receipt" for e in rev["events"]) == 1


def test_bench_sample():
    from experiments.E017.micro import sample

    a = sample()
    assert len(a) == 36
    assert all(("D1" in x["pred"]) == (x["mode"] == "L") for x in a.values())
