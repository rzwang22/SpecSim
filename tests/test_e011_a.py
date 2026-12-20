from dataclasses import FrozenInstanceError, fields
import pytest
from specsim.online import simulate
from experiments.E010.generate import terms, empty


def case(**kwargs):
    a = dict(empty("A", "ab"), drafts={"": ["a"], "a": []}, scores={"": [["a", 900]]}, budget=2)
    return dict(
        dict(
            requests=[a],
            selector="root_only",
            batch_budget=3,
            m=2,
            d=2,
            x=2,
            y=3,
            v={"kind": "fixed", "us": 5},
            deadlines={"A": terms(11, 5)},
            admission="fill",
            forest=True,
        ),
        **kwargs,
    )


def events(log, name):
    return [e for e in log if e["event"] == name]


def test_old():
    args = case(selector="trim")
    del args["forest"]
    assert events(simulate(**args), "commit")[0]["t_us"] == 12


@pytest.mark.parametrize("rule", ["fill", "deadline", "split", "split_guard", "first_only", {"cap": 1}])
def test_root(rule):
    args = case(admission=rule)
    jobs = []
    wall = []
    log = simulate(**args, registrations=jobs, selection_ns=wall)
    assert log == simulate(**args, reverse=True)
    assert log[0]["protocol"] == "online-4"
    assert [e["t_us"] for e in events(log, "commit")] == [12, 24]
    assert len(events(log, "pending")) == len(events(log, "retire")) == 1
    assert not events(log, "accept")
    assert [j["stage"] for j in jobs] == list("DXVYDXVY") and len(wall) == 2
    for i, e in enumerate(events(log, "select")):
        assert events(log, "prepared")[i]["seq"] < e["seq"] < events(log, "sent")[i]["seq"]
        x = e["analysis"]
        assert (x["t0"], x["t_D"], x["C0"], x["H0"]) == (12 * i, 12 * i + 2, 12 * i + 12, 12 * i + 24)
        assert x["members"][0]["h"] is (not i) and x["members"][0]["c"] == i
        assert e["rows"] == 1 and e["idle"] == 2 and not e["picks"]
        assert x["choices"][0]["M"] == int(i == 0)


def test_public(monkeypatch):
    from specsim import forest

    seen = []
    fn = forest.select

    def watch(name, view, prices):
        seen.append(view)
        assert {f.name for f in fields(view)} == {"budget", "offers", "t0", "t_D", "members"}
        assert all(o.request_id == q.request_id for o, q in zip(view.offers, view.members))
        with pytest.raises(FrozenInstanceError):
            view.members[0].h = False
        return fn(name, view, prices)

    monkeypatch.setattr(forest, "select", watch)
    args = case()
    args["requests"].append(empty("Z", "z", 1))
    args["deadlines"]["Z"] = terms(1)
    log = simulate(**args)
    assert [p.request_id for p in seen[0].offers] == ["A"]
    assert seen[0].offers[0].options[0].node.path == "a"
    assert events(log, "arrival")[1]["seq"] < events(log, "select")[0]["seq"]


def test_hidden():
    x, y = case(), case()
    for plan, at in [(x, 50), (y, 100)]:
        plan["requests"].append(empty("Z", "z", at))
        plan["deadlines"]["Z"] = terms(at)
    y["requests"][0].update(private_target="xb", drafts={"": ["a"], "x": []})
    a, b = simulate(**x), simulate(**y)
    assert next(e for e, f in zip(a, b) if e != f)["event"] == "target_read"
    assert events(a, "decision")[0] == events(b, "decision")[0]


@pytest.mark.parametrize("kind", ["ar", "efficiency", "trim"])
def test_control(kind):
    args = case(selector=kind)
    if kind == "ar":
        args.update(mode="ar_single", batch_budget=None, selector=None)
    log = simulate(**args)
    assert [e["t_us"] for e in events(log, "commit")] == ([5, 10] if kind == "ar" else [12])
    del args["forest"]
    log[0]["protocol"] = "online-3"
    assert log == simulate(**args)


def test_prepublication():
    args = case()
    args["requests"][0]["scores"][""] = [["a", 1001]]
    log = []
    with pytest.raises(ValueError):
        simulate(**args, events=log)
    assert not events(log, "select") and len(events(log, "start")) == 1
