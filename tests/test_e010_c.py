import json
from pathlib import Path
from collections import Counter
import pytest
from specsim.online import simulate
from test_e010_b import four, act


def test_first_control():
    assert act(simulate(**four(), admission="deadline")) == [1, 3]


@pytest.fixture(scope="module")
def runs():
    from experiments.E010.generate import matrix
    from experiments.E010.study import scan

    return list(scan(matrix()))


def test_matrix(runs):
    assert Counter(r["study"] for r in runs) == dict(c1=96, c2=72, c3=72, c4=39, c5=144, fee=48)
    assert len({r["case_id"] for r in runs}) == 471
    for r in runs:
        assert r["steps"] == len(r["actions"]) and r["drain_us"] == r["sync"][-1]


def take(rows, flow, objective, policy="trim", rule="deadline", model="base"):
    (r,) = [
        r
        for r in rows
        if (r["flow"], r["objective"], r["policy"], r["rule"], r["model"])
        == (flow, objective, policy, rule, model)
    ]
    return r


@pytest.mark.parametrize("mode", ["trim", "efficiency", "ar_single"])
def test_first(runs, mode):
    t = take(runs, "four", "tight", mode)
    ar = mode == "ar_single"
    assert t["actions"] == ([2, 2] if ar else [1, 3])
    assert list(t["times"].values()) == ([[5], [5], [10], [10]] if ar else [[5], [16], [16], [16]])
    assert t["passed"] == 4
    assert take(runs, "four", "tight", mode, "split")["passed"] == 3
    tail = take(runs, "four", "tail", mode)
    assert tail["actions"] == [4] and tail["passed"] == 3
    for variant in ["equal", "wide"]:
        row = take(runs, "four", variant, mode)
        assert row["actions"] == [4] and row["passed"] == 4


def test_period(runs):
    for mode in ("trim", "efficiency"):
        assert take(runs, "resident", "relaxed", mode)["times"]["A"] == [5, 16]
        t = take(runs, "resident", "strict", mode)
        assert (t["actions"], t["sync"], t["passed"]) == ([1, 0, 3], [5, 10, 21], 4)
        for rule in ("split", "first_only"):
            assert take(runs, "resident", "strict", mode, rule)["times"]["A"] == [5, 16]
    assert take(runs, "multiple", "strict")["times"]["A"][:2] == [7, 7]


def test_wrong_prediction(runs):
    for mode in ("trim", "efficiency"):
        r = take(runs, "tree", "tight", mode, "split")
        assert (r["logical_rows"], r["physical_rows"], r["sync"], r["passed"]) == ([8], [8], [19], 3)
    a, b = [take(runs, "tree", "tight", m) for m in ("trim", "efficiency")]
    assert (a["actions"], a["physical_rows"], a["logical_rows"], a["sync"], a["passed"]) == (
        [1, 3],
        [2, 8],
        [2, 6],
        [7, 26],
        0,
    )
    assert (b["actions"], b["physical_rows"], b["logical_rows"], b["sync"], b["passed"]) == (
        [1, 3, 0],
        [2, 4, 2],
        [2, 4, 2],
        [7, 18, 25],
        3,
    )
    assert b["times"] == dict(A=[7, 7], B=[18, 18], C=[18, 25], D=[18, 25])
    assert b["joint_passed"] == 1
    assert take(runs, "empty", "tight")["actions"][:2] == [1, 1]


def test_guard(runs):
    for rule, t, passed in [("fill", 54, 1), ("split", 62, 8), ("split_guard", 73, 0), ("deadline", 62, 8)]:
        r = take(runs, "long", "long", rule=rule)
        assert r["times"]["L"] == [t] and r["passed"] == passed


def test_mixed(runs):
    from experiments.E010.generate import matrix

    c = next(c for c in matrix()["cases"] if c["id"] == "mixed")
    old = json.loads(Path("experiments/E009/c5.json").read_text())["cases"][0]
    assert all(c[k] == old[k] for k in ("requests", "m", "budgets", "d", "x", "y"))
    assert c["models"][0] == old["models"][0]
    for i, s in enumerate(sorted(c["requests"], key=lambda r: r["arrival_us"])):
        b = c["objectives"]["tiered"][s["id"]]
        assert (b["first_budget_us"], b["period_us"]) == ((60, 24) if i % 2 else (18, 12))
    for model in ("bins", "no4"):
        for mode in ("trim", "efficiency", "ar_single"):
            r = take(runs, "mixed", "wide", mode, model=model)
            assert r["passed"] == 36
            assert r["actions"] == take(runs, "mixed", "wide", mode, "split", model)["actions"]


def test_positive(runs):
    for mode in ("trim", "efficiency"):
        for model, t, actions in [("bins", 16, [3]), ("no4", 22, [2, 1])]:
            for rule in ("split", "deadline"):
                r = take(runs, "cost", "wide", mode, rule, model)
                assert (r["drain_us"], r["actions"]) == (t, actions)


def test_probes():
    from experiments.E010.study import probes

    evidence = list(probes())
    assert {"force", "target", "draft", "first", "period"} <= {r["probe"] for r in evidence}
