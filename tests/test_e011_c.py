from collections import Counter
import pytest
from specsim.online import simulate
from test_e011_a import case


def test_gate():
    assert simulate(**case(selector="deadline_tree"))[-1]["covered"]


@pytest.fixture(scope="module")
def grid():
    from experiments.E011.generate import matrix
    from experiments.E011.study import scan

    return {
        (r["flow"], r["model"], r["objective"], r["rule"], r["policy"], r["cap"]): r
        for r in scan(matrix())
    }


def take(grid, flow, policy="deadline_tree", rule="fill", goal="base", model="base"):
    return grid[flow, model, goal, rule, policy, None]


def test_counts(grid):
    assert Counter(r["study"] for r in grid.values()) == dict(
        c1=38, c2=96, c3=72, c4=72, c5=329, sensitivity=70
    )
    assert len(grid) == 677


def test_joint(grid):
    cells = [
        take(grid, "joint", p, r) for r in ("fill", "deadline") for p in ("efficiency", "deadline_tree")
    ]
    assert [r["passed"] for r in cells] == [1, 1, 0, 2]
    assert [r["sync"] for r in cells] == [[11], [11], [7, 14], [5, 12, 17]]
    assert cells[-1]["actions"] == [1, 1, 0] and cells[-1]["accepted"] == 0
    assert cells[-1]["times"] == {"A": [5, 12], "B": [12, 17]}
    assert take(grid, "joint", "root_only", "deadline")["times"] == cells[-1]["times"]
    assert take(grid, "joint", "ar_single", "deadline")["sync"] == [5, 10]


@pytest.mark.parametrize("p", ["tree_rate", "tree_guard", "efficiency"])
def test_shift(grid, p):
    base = take(grid, "shift", p)
    test = take(grid, "shift")
    assert base["picks"][0] == [["A", "a"]] and base["passed"] == 1
    assert test["picks"][0] == [["B", "x"]] and test["passed"] == 2
    assert test["sync"] == [9, 14] and test["logical"] == [3, 1]
    for k in ("jobs", "logical", "physical", "accepted", "busy", "sync"):
        assert test[k] == base[k]
    assert (
        take(grid, "shift", goal="swap")["picks"][0]
        == take(grid, "shift", goal="tie")["picks"][0]
        == [["A", "a"]]
    )
    miss = take(grid, "wrong")
    assert miss["picks"][0] == test["picks"][0] and miss["sync"] == [9, 16] and miss["passed"] == 0
    assert take(grid, "wrong", p)["passed"] == 1


@pytest.mark.parametrize(
    "flow,suffix,score,match",
    [("fork", "abc", 2000, "abc"), ("sib", "ax", 1900, "ab"), ("other", "ax", 1900, "ax")],
)
def test_branch(grid, flow, suffix, score, match):
    t = take(grid, flow)
    assert t["picks"][0] == [["A", "a"], ["A", "ab"], ["A", suffix], ["B", "u"]]
    assert t["matches"][0]["A"] == match
    assert t["W"][0] == score and t["logical"][0] == 6 and t["sync"] == [7, 14]
    if flow == "fork":
        old = take(grid, flow, "efficiency")
        assert old["picks"][0] == [["A", "a"], ["B", "u"], ["B", "uv"], ["A", "ab"]]
        assert t["times"] == {"A": [7] * 4, "B": [7, 7, 14]} and (old["passed"], t["passed"]) == (1, 2)
    else:
        assert t["times"]["A"] == [7, 7, 7, 14]


@pytest.mark.parametrize("flow,n", [("gain", 2), ("one", 1), ("none", 0)])
def test_spec(grid, flow, n):
    assert take(grid, flow, "ar_single")["sync"] == [11, 22]
    assert take(grid, flow, "root_only")["sync"] == [13, 26]
    for p in ("deadline_tree", "efficiency"):
        t = take(grid, flow, p)
        assert t["passed"] == n and t["sync"][0] == 15 and t["accepted"] == n


def test_mixed(grid):
    def check(p, r="deadline"):
        return take(grid, "mixed", p, r, "uniform", "no4")

    sd = check("trim")
    ar = check("ar_single")
    assert sd["passed"] == check("efficiency")["passed"] == check("ar_single", "fill")["passed"] == 8
    assert ar["passed"] == 6 and check("root_only")["passed"] == 2
    assert set(sd["ok"]) - set(ar["ok"]) == {"Q9", "Q25"}
    assert take(grid, "scan", "trim", "deadline", "F39", "no4")["passed"] == 0
    assert [
        take(grid, "scan", "ar_single", "deadline", f"F{n}", "no4")["passed"] for n in (44, 45, 50)
    ] == [6, 7, 8]
