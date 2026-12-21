import json
from pathlib import Path
import pytest
from experiments.E012.codec import PLAN
from experiments.E012.adapter import read, requests
from specsim.forest_plan import plans, normalize
from specsim.online import simulate
from experiments.E012.codec import unpack

TRACE = Path("results/E012/trace")


def test_preflight():
    assert len(PLAN["tariffs"]) * len(PLAN["objectives"]) * len(PLAN["prompts"])//4 == 32
    assert PLAN["arrival_us"] == [0,0,6,11] and PLAN["limit"] == 12


def test_full():
    targets = read(TRACE, "targets")
    roots = read(TRACE, "trees")
    assert [x["id"] for x in targets] == list(PLAN["prompts"])
    for x in targets:
        y = x["tokens"]
        assert 1 <= len(y) <= 12 and y == x["causal"] and 0 not in y[:-1]
        assert (x["stop"] == "eos" and y[-1]==0) or (len(y)==12 and y[-1] and x["stop"]=="limit")
        group = [z for z in roots if z["id"] == x["id"]]
        assert [z["prefix"] for z in group] == [y[:i] for i in range(len(y))]
        for r in group:
            q = r["queries"]
            assert len(q[0]["edges"]) == 2
            assert [b["branch"] for b in q[1:]] == [[e["id"]] for e in q[0]["edges"]
                                                    if e["id"] and len(r["prefix"])<11]


@pytest.mark.parametrize("variant", ["prob","rank","positive"])
def test_matrix(variant):
    from experiments.E012.matrix import configs
    seen = set()
    for flow,cfg in configs(TRACE,variant):
        for tag, args in plans(normalize(json.dumps(cfg))):
            k = tag["case_id"]
            assert k not in seen and tag["flow"] == flow
            seen.add(k)
            assert (tag["policy"] == "ar_single") == (tag["B"] is None)
            if variant != "prob":
                assert tag["rule"]=="deadline" and tag["policy"] in [*PLAN["ablation"],"ar_single"]
            assert [r["limit"] for r in args["requests"]] == [12]*4
    assert len(seen) == (768 if variant=="prob" else 128)


@pytest.mark.parametrize("n",range(1,9))
def test_outputs(n):
    from experiments.E012.matrix import configs
    flow = f"S{n:02}"
    cfg = dict(configs(TRACE,"prob"))[flow]
    truth = {r["id"]:r["tokens"] for r in read(TRACE,"targets") if r["id"].startswith(flow)}
    for tag, args in plans(normalize(json.dumps(cfg))):
        if tag["rule"] != "deadline" or tag["policy"] not in ("deadline_tree","ar_single"):
            continue
        log = simulate(**args)
        assert log == simulate(**args,reverse=True)
        assert {e["request_id"]:unpack(e["prefix"]) for e in log if e["event"]=="stop"} == truth
        assert not any(e["execution"]["fallback"] for e in log if e["event"]=="start" and e["stage"]=="V")


def test_rank_transform():
    a,b,c = [list(requests(TRACE, v)) for v in ("prob","rank","positive")]
    for p,r,z in zip(a,b,c,strict=True):
        for key in set(p)-{"scores"}:
            assert p[key]==r[key]==z[key]
        for root,items in p["scores"].items():
            assert dict(z["scores"][root]) == {path:dict(r["scores"][root])[path] if q else 0
                                              for path,q in items}


def test_shift():
    from experiments.E012.compare import divergence
    a = dict(t=0, members=["a","b"], roots=[[],[]], pool=[["a",[1]],["b",[2]]],
             picks=[["a",[1]]], rows=[2,1], P=3, cost=9, accepted=1, seq=20)
    b = dict(a,picks=[["b",[2]]],rows=[1,2],accepted=0)
    assert divergence([a],[b])["kind"]=="transfer"
    assert divergence([a],[dict(a,accepted=0)])["kind"]=="same"
    with pytest.raises(ValueError):
        divergence([a],[dict(b,roots=[[],[5]])])
