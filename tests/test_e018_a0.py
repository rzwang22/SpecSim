import pytest
from experiments.E018.probe import (
    altered,
    reports,
    staged,
    switching,
    setup,
    staged_replay,
    switch_replay,
)


@pytest.fixture(params=[staged, switching], ids=["staged", "switch"])
def pair(request):
    def execute(args):
        if request.param == staged:
            args.pop("tau")
        return request.param.execute(**args)["events"]

    return execute, staged_replay.replay if request.param == staged else switch_replay.replay


@pytest.mark.parametrize(
    "field,value",
    [(k, v) for k in ("goal", "phase_cap") for v in [-1, True, False, 0.0, 1.0, 1]]
    + [("method", "block"), ("service", {}), ("budget", 3.0)],
)
def test_entry(pair, field, value, monkeypatch):
    kw = setup("L", 0, False, 0)
    kw["requests"][1][field] = value
    kw["requests"] = iter(kw["requests"])
    monkeypatch.setattr(staged.Engine, "run", lambda *_: pytest.fail("entered engine"))
    with pytest.raises(ValueError):
        pair[0](kw)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "bad",
    [
        [("a", 400), ("a", 200)],
        [("a", True)],
        [("a", 1.0)],
        [("a", 600), ("b", 401)],
        [("aa", 200)],
        [("a", 0), ("b", 0), ("c", 0)],
        [(1, 0)],
        [("", 1)],
    ],
)
def test_mixed(pair, bad, reverse):
    a = setup("L", 0, False, 0)
    if reverse:
        a["requests"].reverse()
    del a["source"].first["q", ""]
    a["source"].first["p", ""] = bad
    with pytest.raises(ValueError):
        pair[0](a)


@pytest.mark.parametrize("gap", [False, True])
def test_positive(pair, gap):
    a = setup("L", 0, False, 0)
    for p in a["requests"]:
        p.update(goal=0, phase_cap=0, comment="public")
        a["source"].first[p["id"], ""] = [("a", 0)]
    if gap:
        del a["source"].first["q", ""]
    a["requests"] = iter(a["requests"])
    log = pair[0](a)
    assert pair[1](log)["ticks"] == log[-1]["t_us"]
    if gap:
        assert log[-1]["t_us"] == 1994 and not any(
            x["event"] == "pending" or x["stage"] == "V" for x in log
        )
    else:
        assert log[-1]["covered"]


@pytest.mark.parametrize("tag", ["answer", "calls", "index"])
def test_entrances(tag):
    assert all(result != "accepted" for _, result in reports(tag))


@pytest.mark.parametrize(
    "tag", ["answer", "calls", "index", "root", "shape", "key", "ref", "drop", "range", "score"]
)
def test_cpu(tag):
    from experiments.E018.legacy import audit

    with pytest.raises(ValueError):
        audit(altered(tag))


def test_reorder():
    from experiments.E018.legacy import audit

    assert audit(altered("clean")) == audit(altered("order"))


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("edge", [[("q", 501)], [("q", 1), ("r", 1)], [(True, 0)]])
def test_child_gap(reverse, edge):
    kw = setup("F", 0, False, 0)
    kw.pop("tau")
    kw["requests"][1].update(limit=2, private_target="de")
    if reverse:
        kw["requests"].reverse()
    first = {("p", ""): [("a", 500)], ("q", ""): [("a", 500)]}
    kw["source"] = staged.Layers(first, {("p", "", "a"): edge})
    with pytest.raises(ValueError):
        staged.execute(**kw)


@pytest.mark.parametrize("field", ["goal", "phase_cap"])
def test_zero_equal_default(pair, field):
    a = setup("L", 0, False, None)
    b = setup("L", 0, False, None)
    a["requests"][0][field] = 0
    assert pair[0](a) == pair[0](b)
