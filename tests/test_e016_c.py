import pytest


def test_matrix():
    from experiments.E016.matrix import matrix

    a = list(matrix())
    assert len(a) == len(set(a)) == 416


@pytest.mark.parametrize(
    "rule,total,n,d2,deep",
    [
        ("A", 1016022, 192, 0, 0),
        ("L", 943584, 130, 0, 0),
        ("F", 1299295, 129, 125, 33),
        ("U", 935684, 128, 2, 2),
    ],
)
def test_main(rule, total, n, d2, deep):
    from experiments.E016.matrix import trial

    r = [trial(("4902", "S0" + str(i), "equal", rule))[1] for i in range(1, 9)]
    assert [sum(x[k] for x in r) for k in ("ticks", "rounds", "expanded", "deep")] == [
        total,
        n,
        d2,
        deep,
    ]


def test_scan():
    from experiments.E016.scan import sweep

    assert [sum(row[1:]) for row in sweep([2551, 2552])] == [1016006, 1016136]


def test_fit():
    from experiments.E016.sensitivity import errors

    assert [round(x["total"], 4) for x in errors()] == [13.9607, 10.5671, 3.2232]


def test_bench():
    from experiments.E016.micro import sample, shallow

    class Net:
        calls = 0

    def dummy(net, seq, k):
        assert k == 2
        net.calls += 1
        return [[(1, 555555), (2, 333333)] for _ in seq], dict(total=1)

    n = Net()
    assert shallow(n, [dict(x=[1])], dummy)[0] == [[[[1], 555], [[2], 333]]]
    assert n.calls == 1
    assert len(sample()) >= 5


def test_fork():
    from experiments.E016.matrix import trial, flips

    key = ("4902", "S05", "equal", "U")
    raw, row = trial(key)
    assert row["ticks"] == 122938
    assert [len(x[0]["plan"]) for x in flips(key, raw)] == [1, 1]
