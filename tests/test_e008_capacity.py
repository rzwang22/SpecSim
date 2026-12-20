from copy import deepcopy

import pytest

from experiments.E007.counterfactual import search
from experiments.E007.hindsight import enumerate_paths
from experiments.E008.a0 import INPUT, execute, original, probe
from specsim.experiment_config import load_cases


def sample():
    return load_cases(INPUT.read_bytes(), shaped=True, extra_policies=("trim", "efficiency"))[0]


@pytest.mark.parametrize("implementation", ["producer", "auditor"])
@pytest.mark.parametrize("variation", ["base", "zero", "multiple", "nonoptimal", "last"])
def test_all_reachable_publications(implementation, variation):
    c = sample()
    (r,) = c["requests"]
    if variation == "multiple":
        c["m"] = 2
        c["requests"].append(dict(deepcopy(r), id="S", capacity=3))
    if variation == "zero":
        r["scores"]["a"][-1][1] = 0
    if variation == "nonoptimal":
        r["budget"] = 2
    if variation == "last":
        r["limit"] = 3
    m = c["models"][0]
    with pytest.raises(ValueError) as error:
        enumerate_paths(c, 6, m) if implementation == "producer" else search(c, m, 6)
    assert all(k in str(error.value) for k in ("R", "'a'", "3", "capacity", "2", "history"))


def test_old_proof_rejected_by_final_checker(tmp_path):
    *models, result = probe(tmp_path / "data")
    assert all(
        m["regular"]["drain_us"] == 17
        and m["selected"] == 1
        and m["last_release"] == 7
        and "capacity" in m["forced"]
        for m in models
    )
    assert "capacity" in result["audit"] and "history" in result["audit"]


def test_controls_and_unreachable_excess():
    for expanded in (True, False):
        c = sample()
        (r,) = c["requests"]
        if expanded:
            r["capacity"] = 3
        else:
            r["drafts"]["a"].pop()
            r["scores"]["a"].pop()
        r["drafts"]["x"] = ["xa", "xb", "xc", "xd"]
        r["scores"]["x"] = [[p, 100] for p in r["drafts"]["x"]]
        for m, t in zip(c["models"], (14, 16), strict=True):
            assert enumerate_paths(c, 6, m) == search(c, m, 6)
            assert search(c, m, 6)["fastest_us"] == execute(c, m, [0, 2])["drain_us"] == t


def test_forced_terminal_histories():
    assert len(list(original())) == 20


def test_overflow_strictly_outside_minimum_paths():
    from experiments.E008.strict_capacity import inspect

    observed = inspect()
    assert observed["original_ties"] == [[0, 1, 0], [1, 0, 0]]
    assert observed["fastest"] == [[1, 1]]
    assert min(p["drain_us"] for p in observed["legal_paths"] if p["ks"][0] == 0) == 17
    assert all("capacity" in observed[k] for k in ("producer", "checker"))
