import pytest


@pytest.mark.parametrize(
    "kind,t,v",
    [
        ("P", 0, [-17032]),
        ("R0", 0, [-11051, -11483, -11288]),
        ("R+", 0, [-11655, -12070, -12003]),
        ("R0", 750, [949, 517, 712]),
        ("RB", 750, [737, 325, 512]),
        ("RS", 750, [542, 130, 213]),
        ("R+", 750, [345, -70, -3]),
        ("Rsep", 750, [337, -87, 79]),
        ("R+", 800, [1145, 730, 797]),
    ],
)
def test_predict(kind, t, v):
    from experiments.E020.bounds import study, delta

    x = study()
    assert [
        delta(x["lines"], "N", kind, b, t)[-1] for b in ([0] if kind == "P" else range(19001, 19004))
    ] == v


def test_cross():
    from experiments.E020.bounds import study

    x = study()
    assert x["ranges"]["N"]["R0"] == [[718, 1064]]
    assert x["ranges"]["N"]["R+"] == [[755, 1064]]
    assert [q[1] for q in x["lines"]["P0"]["N"]["IT"]] == [2, 1, 2, 2, 2, 2, 3, 2]
    assert x["den"] == [7147916, 7094541, 7011625]


@pytest.mark.parametrize(
    "fixed,index,result", [(True, 0, [7, 4, 9]), (True, 1, [10, 10, 10]), (False, 1, [10, 10, 10])]
)
def test_subsets(fixed, index, result):
    from experiments.E020.bounds import study

    a = study()["noise"]
    assert [
        sum(q["N"][index] > 0 for q in a if q["fixed"] == fixed and q["b"] == b)
        for b in range(19001, 19004)
    ] == result


@pytest.mark.parametrize("kind,expected", [("R+", 25), ("Rsep", 7), ("R0", 2), ("RB", 21)])
def test_joint(kind, expected):
    from experiments.E020.bounds import sample

    # total+build = 21,4,24; total+build+select = 24,26,25
    a = [
        dict(total=1, build=20, select=3),
        dict(total=2, build=2, select=22),
        dict(total=23, build=1, select=1),
    ]
    assert sample(a, kind) == expected


@pytest.mark.parametrize("n,d,expected", [(1, 100000, 1), (3, 10000, 2), (5, 10000, 3)])
def test_round(n, d, expected):
    from experiments.E020.bounds import tick

    assert tick(n, d) == expected
