import pytest
from experiments.E019.probe import requests, execute, replay, run


@pytest.mark.parametrize("n", [0, 1, 4, 5, 8, 9])
@pytest.mark.parametrize("back", [False, True])
def test_general(n, back):
    a = requests(n)
    if back:
        a["requests"].reverse()
    a["requests"] = iter(a["requests"])
    v = execute(**a)["events"]
    x = replay(v)
    assert x["ticks"] == v[-1]["t_us"] and x["n"]["complete"] == n
    if n == 5 and not back:
        assert x["ticks"] == 133326
    assert all("tiered" not in p for p in x["people"].values())


def test_zero():
    a = requests(8)
    a["requests"][4]["limit"] = 0
    a["secondary"] = {k: dict(first_budget_us=1, period_us=1) for k in a["deadlines"]}
    v = replay(execute(**a)["events"])
    assert v["people"]["extra"]["state"] == "zero"
    assert v["people"]["alias-35"]["tiered"]["first_late"] == 1


@pytest.mark.parametrize("bad", ["duplicate", "map", "negative", "bool", "list"])
def test_map(bad, monkeypatch):
    from specsim.staged import Engine

    a = requests()
    s = a["secondary"] = a["deadlines"].copy()
    if bad == "duplicate":
        a["requests"].append(a["requests"][0])
    elif bad == "map":
        s.pop("extra")
    elif bad == "list":
        a["secondary"] = list(s.items()) * 2
    else:
        s["extra"] = dict(first_budget_us=True if bad == "bool" else -1, period_us=1)
    monkeypatch.setattr(Engine, "run", lambda *_: pytest.fail("work"))
    with pytest.raises(ValueError):
        execute(**a)


@pytest.mark.parametrize("side", ["price", "audit"])
@pytest.mark.parametrize(
    "tag",
    [
        "overlap",
        "build",
        "select",
        "minus",
        "boundary",
        "one",
        "every",
        "swap",
        "duplicate",
        "missing",
        "type",
        "extra",
    ],
)
def test_reject(side, tag):
    with pytest.raises(ValueError):
        run(tag, side)


@pytest.mark.parametrize("side", ["price", "audit"])
def test_positive(side):
    assert run("", side) == run("exact", side) == run("reorder", side)


def test_context():
    from experiments.E018.inspection import truth

    with pytest.raises(ValueError):
        truth([([1], [2]), ([1], [3])])
    assert truth([([1], [2]), ([1], [2])]) == {(1,): 2}
