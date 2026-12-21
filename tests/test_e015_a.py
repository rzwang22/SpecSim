from copy import deepcopy
import pytest


def request(i="a", arrival=0, target="abc", limit=3, h=7):
    return dict(
        id=i,
        arrival_us=arrival,
        prompt="q",
        prompt_tokens=h,
        limit=limit,
        method="tree",
        depth=2,
        capacity=4,
        budget=3,
        private_target=target,
        drafts={"": [], "a": ["ab"], "ab": []},
        scores={"": [], "a": [["ab", 900]], "ab": []},
    )


def run(rule="alternate", tau=500, requests=None, reverse=False, w=0, controls=None):
    from specsim.routing import Rule, execute, manifest
    from experiments.E014.fit import train

    items = [request()] if requests is None else requests
    args = dict(
        requests=items,
        d=2000,
        curve=train()[0],
        tau=tau,
        rule=Rule(rule, w),
        case="fixture",
        deadlines={r["id"]: dict(first_budget_us=14000, period_us=6000) for r in items},
    )
    return execute(**args, reverse=reverse, plan=manifest(args, controls) if controls else None)


def modes(log):
    return "".join(e["chosen"] for e in log if e["event"] == "route")


@pytest.mark.parametrize(
    "rule,tau,string,drain",
    [("A", 500, "AAA", 14717), ("S", 500, "SS", 13853)]
    + [("alternate", v, "AS", 11853 + v) for v in [0, 500, 1999, 2000, 2001]],
)
def test_three(rule, tau, string, drain):
    log, jobs = run(rule, tau)
    assert (modes(log), log[-1]["t_us"]) == (string, drain)
    assert log[-1]["covered"] and run(rule, tau, reverse=True) == (log, jobs)
    assert len(jobs) == len(string) + string.count("S") + int(tau > 0 and string == "AS")
    if string == "AS":
        assert next(x for x in log if x["event"] == "select")["analysis"]["winner"]["T"] == 6989
        assert [x["tokens"] for x in log if x["event"] == "commit"] == [["a"], ["b", "c"]]
    if string == "AAA":
        assert not any(x["event"] in ("draft_read", "select", "pending") for x in log)


@pytest.mark.parametrize("t", [4865, 5363, 5364, 5365])
def test_busy(t):
    log, jobs = run(requests=[request(), request("b", t)])
    assert [e["members"] for e in log if e["event"] == "start" and e["step"] == 2] == [["a"]] * 3
    assert next(e for e in log if e["event"] == "admit" and e["request_id"] == "b")["t_us"] == 12353
    assert [j["stage"] for j in jobs][:4] == ["V", "W", "D", "V"]


@pytest.mark.parametrize("tau", [-1, True, 0.5])
def test_bad_cost(tau):
    with pytest.raises(ValueError):
        run(tau=tau)


@pytest.mark.parametrize("v", [-1, True, 256, 1.2])
def test_mask(v):
    with pytest.raises(ValueError):
        run("mask", w=v)


def test_gap():
    r = request()
    for k in ("scores", "drafts"):
        r[k].pop("")
    assert run("A", requests=[r])[0][-1]["covered"]
    log, jobs = run("S", requests=[r])
    assert not log[-1]["covered"] and log[-1]["t_us"] == 2000 and len(jobs) == 1


def test_idle():
    log, jobs = run(requests=[request(limit=1), request("b", 20000, limit=1)])
    assert modes(log) == "AS" and jobs[1]["t_us"] == 20000 and log[-1]["t_us"] == 27364
    assert not run(requests=[])[1]


def test_twice():
    r = request()
    r["drafts"]["a"] = r["scores"]["a"] = []
    log, jobs = run(requests=[r])
    assert modes(log) == "ASA" and log[-1]["t_us"] == 17717
    assert sum(j["stage"] == "W" for j in jobs) == 2


def test_forced():
    row = dict(stage="mode", action="S", step=1, members=["a"], roots=[""])
    log, jobs = run("A", controls=[row])
    assert modes(log) == "SAA" and log[-1]["t_us"] == 17217
    row.update(step=2, roots=["a"])
    tree = dict(row, stage="tree", action=[])
    log, jobs = run("A", controls=[row, tree])
    s = next(x for x in log if x["event"] == "select")["analysis"]
    assert s["natural"]["winner"]["k"] == 1 and s["natural"]["runner"]["k"] == s["winner"]["k"] == 0
    assert len([e for e in log if e["event"] == "receipt"]) == 2
    with pytest.raises(ValueError):
        run("A", controls=[tree])
    with pytest.raises(ValueError):
        run("S", controls=[dict(row, roots=["b"])])


@pytest.mark.parametrize("target", [False, True])
def test_hidden(target):
    r = request()
    a, _ = run("S", requests=[r])
    other = deepcopy(r)
    if target:
        other["private_target"] = "dbc"
    else:
        other["drafts"][""] = ["a"]
        other["scores"][""] = [["a", 1]]
    b, _ = run("S", requests=[other])
    diff = next(i for i, (x, y) in enumerate(zip(a, b)) if x != y)
    assert a[diff]["event"] == ("target_read" if target else "draft_read")
    assert a[diff]["t_us"] == (6864 if target else 2000)
