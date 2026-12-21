import pytest
from dataclasses import fields
from experiments.E016.fit import fit, scalar
from specsim.staged import Layers


def sample(rule="IT", tau=125):
    req = dict(
        id="p",
        prompt_tokens=7,
        limit=3,
        arrival_us=0,
        private_target="abc",
        budget=3,
        method="tree",
        capacity=4,
        depth=2,
    )
    return dict(
        requests=[req],
        rule=rule,
        tau=tau,
        curve=fit()[0],
        fees=scalar(4902),
        source=Layers({("p", p): [] for p in ("", "a", "ab")}, None),
    )


def add(a, t, i="q", limit=1):
    a["requests"].append(dict(a["requests"][0], arrival_us=t, id=i, private_target="d", limit=limit))
    a["source"].first[i, ""] = []
    return a


def go(a, **kw):
    from specsim.switching import execute

    return execute(**(a | kw))["events"]


def find(e, k, s=None):
    return [x for x in e if x["event"] == k and (s == None or x["stage"] == s)]


def act(e):
    return "".join(x["action"] for x in find(e, "begin"))


def test_public():
    from specsim.switch_rules import View, decide

    assert [x.name for x in fields(View)] == ["first", "delivered", "remaining"]
    x = View(False, (2, 0), (1, 3))
    assert decide("IT", x) == "L"
    with pytest.raises(AttributeError):
        x.first = True


@pytest.mark.parametrize(
    "rule,actions", [("A", "AAA"), ("L", "LLL"), ("I", "ALL"), ("T", "LLA"), ("IT", "ALA")]
)
@pytest.mark.parametrize("tau", [0, 125])
def test_paid(rule, actions, tau):
    a = sample(rule, tau)
    if rule == "A":
        a["source"] = None
    e = go(a)
    assert act(e) == actions and e == go(a, reverse=True)
    switches = sum(i != j for i, j in zip(actions, actions[1:]))
    assert sum(x["changed"] for x in find(e, "begin")) == switches
    assert e[-1]["t_us"] == 14717 + 1994 * actions.count("L") + tau * switches
    assert not find(e, "create", "D2")
    assert len(find(e, "create", "W")) == (switches if tau else 0)
    for x in find(e, "start", "W"):
        assert x["resource"] == "switch" and x["duration_us"] == tau
        job = next(y for y in e if x["work_id"] in y["deps"])
        assert job["event"] == "create" and job["t_us"] == x["t_us"] + tau
    for x in find(e, "select"):
        assert x["winner"]["T"] == 1994 + x["winner"]["V"]


@pytest.mark.parametrize("tick", [4864, 4865, 4988, 4989, 4990])
def test_w(tick):
    a = add(sample(), tick)
    e = go(a)
    assert e == go(a, reverse=True)
    assert find(e, "arrival")[1]["t_us"] == tick
    assert find(e, "start", "W")[0]["members"] == (["p", "q"] if tick == 4864 else ["p"])
    assert find(e, "start", "D1")[0]["t_us"] == 4989


def test_idle():
    a = sample("I")
    a["requests"][0]["limit"] = 1
    e = go(add(a, 20000))
    assert act(e) == "AL" and find(e, "start", "W")[0]["t_us"] == 20000
    assert len(find(go(a, rule="A"), "create", "W")) == 0
    assert not find(go(sample(), requests=[]), "begin")


@pytest.mark.parametrize("t", [True, False, -1, 0.0, None])
def test_tau(t):
    with pytest.raises(ValueError):
        go(sample(tau=t))


def test_grant():
    from specsim.switching import control

    a = sample()
    grant = control(find(go(a), "begin")[0], "L")
    e = go(a, plan=[grant])
    assert act(e) == "LLA" and len(find(e, "receipt")) == 1
    for bad in (
        [],
        False,
        0,
        {},
        [grant, grant],
        *[
            [grant | {k: v}]
            for k, v in dict(
                step=99,
                stage="extend",
                case="q",
                slots=[None, "p"],
                members=[],
                roots=["a"],
                action="F",
            ).items()
        ],
    ):
        with pytest.raises(ValueError):
            go(a, plan=bad)


def test_gaps():
    a = sample()
    del a["source"].first["p", "a"]
    e = go(a)
    assert not e[-1]["covered"] and e[-1]["t_us"] == 6983
    a["requests"][0]["private_target"] = ""
    e = go(a)
    assert not e[-1]["covered"] and len(find(e, "start")) == 1
    a["requests"][0]["private_target"] = "␃"
    assert go(a)[-1]["t_us"] == 4864


def test_isolation():
    a = sample()
    e = go(a)
    del a["source"].first["p", ""]
    assert go(a) == e
    a["requests"][0]["private_target"] = "xbc"
    n = find(e, "target_read")[0]["seq"] - 1
    assert go(a)[:n] == e[:n] and go(a)[n] != e[n]
    a = add(sample(), 8000, limit=0)
    assert [x for x in go(a) if x["t_us"] < 8000] == [x for x in e if x["t_us"] < 8000]
