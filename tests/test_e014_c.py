import pytest


def test_cut():
    from experiments.E014.frozen import scan

    r = scan()[0]
    assert r["steps"] == [577, 123, 47, 42]
    assert r["states"][0:2] == [385, 81] and r["states"][-1] == 30


def test_coverage():
    from experiments.E014.support import assess

    x = assess()
    assert x["coverage"] == [194, 40, 184, 194]
    assert x["unknown"]["M2"]["wape"] == pytest.approx(0.047, abs=0.0001)
    assert x["unknown"]["M0"]["wape"] == pytest.approx(0.0357, abs=0.0001)
    assert len(x["pairs"]) == 24
    assert x["pairs"]["S03/efficiency/tree_guard"]["observed"] == -420250
    assert x["pairs"]["S03/efficiency/tree_guard"]["M2"] == 0


def test_forced():
    from experiments.E014.matrix import pair_example

    x = pair_example()[0]
    assert [(e["V"], e["out"], e["ns"]) for e in x] == [(4977, 4, 6755500), (4711, 3, 6579917)]
    assert x[0]["roots"] != x[1]["roots"]
    assert all(i > j for i, j in zip(x[0]["blocks"], x[1]["blocks"]))


@pytest.mark.parametrize(
    "d,term,t,ar", [(4902, "tiered", 7, 8), (4902, "equal", 6, 16), (2000, "tiered", 11, 8)]
)
def test_anchor(d, term, t, ar):
    from experiments.E014.matrix import trial, summary, PLAN

    for policy, num in [("deadline_tree", t), ("ar_single", ar)]:
        assert sum(len(summary(*trial(d, term, "F", p, policy))["ok"]) for p in PLAN["flows"]) == num


@pytest.mark.parametrize("policy", ["ar_single", "fill", "cap1", "root_only"])
def test_null(policy):
    from experiments.E014.matrix import trial, summary

    a, b = [summary(*trial(4902, "tiered", arm, "S02", policy)) for arm in "XY"]
    assert a == b


def test_keys():
    from experiments.E014.matrix import cases

    a = list(cases())
    assert len(a) == len(set(a)) == 840
