import pytest
from fractions import Fraction as Q


@pytest.mark.parametrize("mode", ["full", "missing", "bad", "tie", "slow", "mixed"])
def test_gate(mode):
    from experiments.E021.publish import verdict

    costs = [dict(L=l, IT=i, A=50, H=11) for l, i in [(10, 14), (18, 10)] * 6]
    if mode == "missing":
        costs.pop()
    if mode in ("tie", "slow", "mixed"):
        for j, v in enumerate(costs):
            v["H"] = 12 if mode == "tie" else 13 if mode == "slow" or j < 6 else 10
    d = verdict(costs, "incomparable" if mode == "bad" else "comparable")
    if mode in ("missing", "bad"):
        assert d["state"] == ("incomplete" if mode == "missing" else "incomparable") and "sign" not in d
    else:
        assert d["state"] == "complete"
        assert d["sign"] == dict(full=1, tie=0, slow=-1, mixed=1)[mode]
        assert d["sessions_agree"] == (mode in ("full", "slow"))
        assert d["blocks_agree"] == (mode == "slow")


@pytest.mark.parametrize("item", ["IT", "H", "A", "L"])
def test_directed(item):
    from experiments.E021.publish import influence

    c = dict(A=0, L=100, IT=103, H=99)
    alt = influence(c, item, 20, 10)
    assert alt == dict(IT=(1, -1), H=(6, 6), A=(1, 1), L=(-4, -4))[item]
    assert influence(c, "H", 20, 10, 12) == (Q(17, 12),) * 2


@pytest.mark.parametrize(
    "clock,expected",
    [
        ([1, 2, 3, 11, 11, 8], [7, 9, 8, -2, -1]),
        ([0, None, None, None, None, 0], [0, None, None, None, None]),
        ([5, 1, 2, 3, 1, 5], [0, 0, 1, 0, 1]),
    ],
)
def test_window(clock, expected):
    from experiments.E021.publish import durations

    assert durations(clock) == expected


@pytest.mark.parametrize(
    "clock",
    [[2, 2, 1, 3, 4, 1], [1, 1, None, None, 0, 2], [0, None, 1, 1, 1, 3], [1, True, 0, 0, 1, 9]],
)
def test_bad_window(clock):
    from experiments.E021.publish import durations

    with pytest.raises(ValueError):
        durations(clock)


def test_post_missing(tmp_path):
    from experiments.E021.post import assess

    x = assess(tmp_path, "E021")
    assert x["status"] == "invalid" and "session" in x["error"]
