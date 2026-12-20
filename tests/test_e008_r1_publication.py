from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path("experiments/E008-R1").resolve()))
from publications import VARIANTS, config, enumerate_paths, observe, search


def prove(c, which):
    m = c["models"][0]
    return enumerate_paths(c, 6, m) if which == "producer" else search(c, m, 6)


@pytest.mark.parametrize("variant", VARIANTS)
def test_engine_and_both_certificates(variant):
    record = observe(variant)
    assert len(record["samples"]) == 4
    for item in record["samples"]:
        time = 14 if item["model"] == "exact2" else 16
        assert item["normal"] == dict(ks=[1, 0, 0], fees=[7, 5, 5], drain_us=17, outputs={"R": "abcd"})
        if variant == "control":
            assert item["producer"] == item["auditor"] == [[[0, 2]], time]
            assert item["forced"]["drain_us"] == time
            assert record["old_proof_check"] == "accepted"
        else:
            assert (item["last_release"], item["selections"]) == (7, 1)
            assert isinstance(item["forced"], str)
            assert record["old_proof_check"] != "accepted"
            for reason in item["producer"], item["auditor"], record["old_proof_check"]:
                assert isinstance(reason, str)
                field = {"A1": "capacity", "A2": "duplicate", "A3": "mass"}[variant]
                assert all(k in reason for k in ["history", "'R'", "'a'", field])


def invalid():
    yield ["abc"], [["abc", 100]], "parent"
    yield ["ax", "abc"], [["ax", 900], ["abc", 0]], "parent"
    yield ["ab", "abc"], [["ab", 100], ["abc", 101]], "mass"
    yield ["a␃", "a␃b"], [["a␃", 100], ["a␃b", 0]], "EOS"
    yield ["abcd"], [["abcd", 100]], "depth"
    yield ["xb"], [["xb", 0]], "root"
    yield ["a"], [["a", 0]], "root"
    yield ["ab"], [["ab", True]], "score"
    yield ["ab"], [["ab", 1001]], "score"
    yield ["ab"], [["ab", 90], ["ab", 90]], "score"
    yield ["ab"], [["ax", 100]], "score"
    yield ["ab"], [], "score"


@pytest.mark.parametrize("which", ["producer", "auditor"])
def test_before_clipping_or_score_conversion(which):
    c = json.loads(config("control"))["cases"][0]
    (r,) = c["requests"]
    r.update(budget=1)
    for paths, pairs, field in invalid():
        r["drafts"]["a"], r["scores"]["a"] = paths, pairs
        with pytest.raises(ValueError) as failure:
            prove(c, which)
        assert all(k in str(failure.value) for k in ("history", "'R'", "'a'", field))


@pytest.mark.parametrize("which", ["producer", "auditor"])
def test_strictly_slower_branch_and_other_member(which):
    c = json.loads(config("control"))["cases"][0]
    (r,) = c["requests"]
    r.update(budget=2)
    r["drafts"]["ab"], r["scores"]["ab"] = ["abc"], [["abc", 700]]
    r["drafts"]["x"] = ["xy", "xy", "xyz"]
    assert prove(c, which)["fastest_ks"] == [[1, 1]]
    r["capacity"] = 3
    valid = deepcopy(r)
    r["drafts"]["a"].append("ab")
    with pytest.raises(ValueError, match="duplicate"):
        prove(c, which)
    c.update(m=2, requests=[dict(valid, id="S"), r])
    with pytest.raises(ValueError, match="'R'.*duplicate"):
        prove(c, which)


def test_optimized_mode_still_rejects_raw_defects(tmp_path):
    path = tmp_path / "config"
    for name in ("A1", "A2", "A3"):
        path.write_bytes(config(name))
        p = subprocess.run(
            [sys.executable, "-O", "-S", "experiments/E007/hindsight.py", "--config", path],
            text=True,
            capture_output=True,
        )
        assert p.returncode != 0 and "history" in p.stderr and not p.stdout
