import json
from pathlib import Path

import pytest

from specsim.admission_plan import parse_plan, plans
from specsim.online import simulate
from test_e009_a import events, first


def cases(group):
    from experiments.E009.generate import matrix
    return parse_plan(json.dumps(matrix()[group]))


def test_previous_anchors():
    assert simulate(**first(), admission="split")[-1]["t_us"] == 35


@pytest.mark.parametrize("group,count", [("c1",1485), ("c2",1331), ("c3",66), ("c4",33), ("c5",36)])
def test_matrix(group,count):
    jobs = list(plans(cases(group)))
    assert len({tag["case_id"] for tag,_ in jobs}) == len(jobs) == count


@pytest.mark.parametrize("policy,sequence,opt", [
    ("ar_single",[39,33,37,30,43,39,37,34,34],29),
    ("efficiency",[65,47,47,38,49,45,43,38,38],35),
    ("trim",[65,47,47,38,49,45,43,38,38],35)])
def test_counterexamples(policy,sequence,opt):
    from experiments.E009.optimal import solve
    cfg = cases("c2")
    target = next(c for c in cfg["cases"] if "trim" in c["policies"])
    values = {}
    for tags, plan in plans(dict(cfg, cases=[target])):
        if tags["policy"] == policy:
            log = simulate(**plan)
            values[tags["cap"] or tags["rule"]] = log[-1]["t_us"]
    assert [values[c] for c in range(1,9)] + [values["fill"]] == sequence
    result = solve(target,policy=="ar_single")
    assert result["minimum"] == opt == values["split"] < min(sequence)
    assert {1,4} <= set(result["first"])


@pytest.mark.parametrize("target,policy,expected", [("ab","trim",40),("xb","trim",42),
                                                     ("ab","efficiency",26),("xb","efficiency",26)])
def test_wrong_shape(target,policy,expected):
    plan = next(p for t,p in plans(cases("c3")) if p["requests"][0]["private_target"] == target
                and t["policy"] == policy and t["rule"] == "split")
    stream = simulate(**plan)
    d = events(stream,"decision")[0]
    assert d["a"] == 8 and d["offers"][7]["current"]["G"] == 19
    assert events(stream,"start")[1]["execution"]["P"] == (16 if policy=="trim" else 8)
    assert stream[-1]["t_us"] == expected


def test_force_and_privacy():
    from experiments.E009.probes import force, privacy
    assert len(list(force())) >= 8
    assert len(list(privacy())) >= 33
