import pytest

from specsim.online import simulate
from test_e009_a import req, first


def budget(f=5, p=5):
    return dict(first_budget_us=f, period_us=p)


def plain(log):
    return [
        dict(e, protocol="online-2")
        if e["event"] == "scenario"
        else {k: v for k, v in e.items() if k not in budget()}
        if e["event"] == "arrival"
        else e
        for e in log
    ]


@pytest.mark.parametrize(
    "times,f,passed,joint,late,avg",
    [
        ([5, 12, 15], 5, False, True, [0, 2, 0], 5),
        ([3, 15], 10, True, False, [0, 0], 12),
        ([5, 5, 5], 5, True, True, [0, 0, 0], 0),
        ([6], 5, False, False, [1], None),
        ([5], 5, True, True, [0], None),
    ],
)
def test_score(times, f, passed, joint, late, avg):
    from specsim.service import score

    for at in (0, 10**12):
        result = score(at, [at + t for t in times], f, 5)
        assert result["late"] == late
        assert result["prefix_ok"] is passed and result["joint_ok"] is joint
        assert result["tpot_us"] == avg


@pytest.mark.parametrize(
    "targets",
    [
        {},
        {"A": budget(), "Z": budget()},
        {"A": {}},
        *({"A": budget(f)} for f in (False, -1, 0, 1.0)),
        {"A": budget(1, True)},
        {"A": dict(budget(), extra=1)},
    ],
)
def test_strict(targets):
    events = []
    with pytest.raises(ValueError):
        simulate([req("A", 0, 1)], mode="ar_single", admission="fill", deadlines=targets, events=events)
    assert not events


def test_frozen():
    from specsim.service import observe

    args = dict(first(), admission="split")
    original = simulate(**args)
    targets = {s["id"]: budget(100, 100) for s in args["requests"]}
    timed = simulate(**args, deadlines=targets)
    assert timed[0]["protocol"] == "online-3"
    assert plain(timed) == original
    assert observe(original, targets) == observe(timed)
    assert observe(timed)["slo"][0]["passed"] == 9
    assert observe(original, {r: budget(1) for r in targets})["slo"][0]["passed"] == 0


@pytest.mark.parametrize("kind", ["empty", "zero", "eos", "d", "v", "miss", "normal"])
def test_boundary(kind):
    from specsim.service import observe

    people = [dict(req("A", 0, 2), method="tree", drafts={"": [], "z": []})]
    if kind == "empty":
        people = []
    elif kind == "zero":
        people = [req("A", 0, 0)]
    elif kind == "eos":
        people[0]["private_target"] = "␃"
    elif kind == "d":
        del people[0]["drafts"]["z"]
    elif kind in ("v", "miss"):
        people[0]["private_target"] = "z"
    if kind not in ("empty", "zero"):
        people.append(req("L", 1000, 0))
    plan = {s["id"]: budget(1 if kind == "miss" else 50) for s in people}
    args = dict(
        requests=people,
        v={"kind": "fixed", "us": 5},
        x=2,
        y=3,
        batch_budget=1,
        selector="trim",
        admission="fill",
    )
    log = simulate(**args, deadlines=plan)
    assert plain(log) == simulate(**args)
    data = observe(log)
    (s,) = data["slo"]
    if kind in ("empty", "zero"):
        assert not s["eligible"] and s["prefix_rate"] is None
    elif kind in ("d", "v", "miss"):
        (row,) = data["slo_requests"]
        assert row["state"] == ("censored_miss" if kind == "miss" else "unknown")
        assert s["prefix_rate"] is None and s["passed"] is None
        assert row["ttft_us"] == 12 and row["count"] == 1
        assert log[-1]["t_us"] == (14 if kind == "d" else 24)
    else:
        assert s["prefix_rate"] == 1
        assert s["tpot_n"] == int(kind == "normal")
        assert len(data["slo_tokens"]) == (1 if kind == "eos" else 2)


def test_original_projection_control():
    assert plain(simulate(**first(), admission="split"))[-1]["t_us"] == 35
