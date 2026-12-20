"""A0.4: cross-check the scalable input oracle before using it on wider batches."""
from itertools import product

import pytest

from e005_reference import Tree, decide
from experiments.E006 import reference as oracle


@pytest.mark.parametrize("policy", ["global", "progress", "round_robin"])
def test_sorted_prefixes_match_full_enumeration(policy):
    # Deliberately non-canonical input order, including tied parents, tied
    # siblings, zero probability mass and nonempty initial committed roots.
    shapes = [{}, {"a": 0}, {"aa": 650, "a": 650, "b": 350},
              {"b": 500, "ab": 250, "aa": 250, "a": 500}]
    for left, right in product(shapes, repeat=2):
        for caps in [(1, 4), (2, 3), (5, 5)]:
            trees = [Tree("Z", "", left, caps[0], 501, 1),
                     Tree("A", "r", {"r"+p: s for p, s in right.items()}, caps[1], 700, 2)]
            for budget in range(2, 10):
                expected = decide(trees, budget, policy)
                picks, counts = oracle.prefix_decision(trees, budget, policy)
                assert picks == expected
                assert counts == dict(candidates=len(left)+len(right), prefixes=1+len(expected))


@pytest.mark.parametrize("n,budget", [(10, 10), (64, 96)])
@pytest.mark.parametrize("policy", ["global", "progress", "round_robin"])
def test_large_batches_do_not_enumerate(monkeypatch, n, budget, policy):
    # 4^n joint subsets before testing the budget in the original oracle.
    # Fail immediately on the old code, without executing that search.
    def forbidden(tree):
        pytest.fail("large-batch oracle attempted subset enumeration")

    monkeypatch.setattr(Tree, "subsets", forbidden)
    specs = [dict(id=f"r{i}", method="tree", limit=1, depth=1, budget=3,
                  private_target="a", drafts={"": ["b", "a"]},
                  scores={"": [["b", 450], ["a", 550]]}) for i in range(n)]
    result = oracle.reference(dict(m=n, requests=specs), policy, budget, dict(kind="exact"))
    # Only root rows at B=n. At B=n+32, the first 32 arrivals take 'a'.
    expected = [(f"r{i}", "a", 2) for i in range(budget-n)]
    assert result["records"]["select"] == [(1, 2, expected, 0)]
    assert result["search"] == [dict(candidates=2*n, prefixes=1+budget-n)]
    assert result["covered"] and result["drain_us"] == 3 + 2*budget
    assert sum(row["accepted"] for row in result["requests"].values()) == budget-n


@pytest.mark.parametrize("scores", [
    {"aa": 1}, {"a": 100, "aa": 101}, {"a": 100, "aa": 70, "ab": 40},
    {"a": True}, {"a": 1001}, {"a": -1}, {"a": 1.5},
])
def test_prefix_oracle_rejects_broken_score_assumptions(scores):
    with pytest.raises(ValueError):
        oracle.prefix_decision([Tree("Z", "", scores, 3, 0, 0)], 3, "global")


def test_prefix_oracle_refuses_infeasible_budget():
    with pytest.raises(ValueError):
        oracle.prefix_decision([Tree("Z", "", {}, 1, 0, 0)], 0, "global")
