import pytest
from experiments.E021.probe import copy
from experiments.E020.actual import check_block, rows
from experiments.E013.work import read


@pytest.mark.parametrize("tag", ["first", "last", "same", "top", "nan", "infinite"])
@pytest.mark.parametrize("load", [rows, read])
def test_strict(tmp_path, tag, load):
    root = copy(tmp_path, tag)
    with pytest.raises(ValueError, match="20001.gz.*1"):
        load(root / "20001.gz")


def test_zero(tmp_path):
    root = copy(tmp_path, "zero")
    with pytest.raises(ValueError, match="mass"):
        check_block(read(root / "20001.gz")[0], 20001, 0)


@pytest.mark.parametrize(
    "tag",
    [
        "ok",
        "output",
        "zero",
        "first",
        "same",
        "last",
        "line",
        "missing",
        "flow",
        "time",
        "bool",
        "rep",
        "extra",
        "nan",
        "top",
    ],
)
def test_status(tmp_path, tag):
    from experiments.E021.post import assess

    r = assess(copy(tmp_path, tag), "E020")
    assert r["status"] == {"ok": "comparable", "output": "incomparable"}.get(tag, "invalid")
    if tag == "ok":
        assert r["counts"]["ppm"] == 1008 and not r["path_changed"] and r["unvisited"] == 1452
    elif tag == "output":
        assert r["counts"]["visited"] == r["counts"]["output"] == 1
        assert r["first_output"][:6] == [20001, "N01", "IT", 0, 17, "N01C"]
    else:
        assert "20001" in r["error"]


@pytest.mark.parametrize(
    "a,b,ok",
    [
        (949724, 0, True),
        (949723, 0, False),
        (1000000, 0, True),
        (500000, 500000, True),
        (15, 15, False),
        (19, 19, True),
        (500001, 500000, False),
        (1, 2, False),
        (True, 0, False),
    ],
)
def test_bound(a, b, ok):
    from experiments.E021.strict import feasible

    assert feasible(a, b) is ok


@pytest.mark.parametrize(
    "actual,hits,arm,loss",
    [([9, 4, 3], 1, 0, 6), ([1, 3, 4], 0, 1, 0), ([3, 3, 3], 0, 1, 0), ([0, 0, 0], 0, 1, 0)],
)
def test_meaning(actual, hits, arm, loss):
    from experiments.E021.scoring import compare

    for order in [[0, 1, 2], [2, 0, 1]]:
        row = lambda v: [(["A", "L", "IT"][j], v[j]) for j in order]
        v = compare(row([1, 4, 3]), row(actual))
        assert (v["it_l_sign_hits"], v["arm_hits"], v["loss"]) == (hits, arm, loss)
        assert v["sign_n"] == v["arm_n"] == 1
        if not any(actual):
            assert v["relative"] is None


@pytest.mark.parametrize("a", ["A A L IT", "A L", "L H IT", "L IT H A", "L L IT", "IT"])
def test_domain(a):
    from experiments.E021.scoring import compare

    with pytest.raises(ValueError):
        compare([(k, 1) for k in a.split()], [("IT", 2), ("L", 1)])


def test_bench_hook():
    from pathlib import Path

    assert "experiments.E021.post" in Path("experiments/E020/reproduce.sh").read_text()
