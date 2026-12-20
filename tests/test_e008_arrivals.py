from copy import deepcopy

import pytest
import simpy

from experiments.E008.fixtures import a1, raw, roots, simple
from specsim.engine import Engine
from specsim.experiment_config import load_cases


def ar(req, **args):
    from specsim.online import simulate

    return simulate(req, mode="ar_single", m=2, v=dict(kind="fixed", us=5), **args)


def pick(events, kind):
    return [e for e in events if e["event"] == kind]


def test_external_clock_and_occupied_arrivals(monkeypatch):
    calls = []
    real = Engine.run

    def wrapper(engine):
        calls.append(engine.env)
        return real(engine)

    monkeypatch.setattr(Engine, "run", wrapper)
    events = ar(iter(a1()["requests"]))
    assert len(calls) == 1 and isinstance(calls[0], simpy.Environment) and calls[0].now == 35
    assert "order" not in events[0] and "P" not in str(events[0])
    assert [e["t_us"] for e in pick(events, "arrival")] == [0, 2, 5, 6, 30]
    assert [e["t_us"] for e in pick(events, "admit")] == [0, 5, 10, 15, 30]
    assert [(e["t_us"], "".join(e["members"]), e["stage"]) for e in pick(events, "start")] == [
        (0, "R", "V"),
        (5, "RS", "V"),
        (10, "RT", "V"),
        (15, "UT", "V"),
        (30, "P", "V"),
    ]
    assert sum(len(e["tokens"]) for e in pick(events, "commit")) == 8
    assert events == ar(a1()["requests"][::-1], reverse=True)
    assert [e["t_us"] for e in pick(ar(a1(13)["requests"]), "release")] == [18, 23, 28, 33, 48]


def test_no_dummy_work_and_no_polling(monkeypatch):
    real, ticks = simpy.Environment.step, []

    def step(env):
        ticks.append(env.peek())
        assert len(ticks) < 80
        return real(env)

    monkeypatch.setattr(simpy.Environment, "step", step)
    assert ar([])[-1]["t_us"] == 0
    late = 10**11
    req = [roots("zero", 7, ""), roots("last", late, "")]
    events = ar(req)
    assert events[-1]["t_us"] == late
    assert not any(pick(events, k) for k in ("admit", "create", "enqueue"))
    events = ar(req + [roots("r", late - 100, "r")])
    assert events[-1]["t_us"] == late and len(pick(events, "start")) == 1


def test_stable_ties_real_registration_reversal(monkeypatch):
    req = [roots(r, 5, r) for r in "ZBA"]
    created = []
    real = simpy.Environment.timeout

    def timeout(env, delay, value=None):
        if value is not None:
            created.append(value)
        return real(env, delay, value)

    monkeypatch.setattr(simpy.Environment, "timeout", timeout)
    normal = ar(req)
    first = created[:]
    created.clear()
    assert normal == ar(req, reverse=True)
    assert len(first) == 3 and first[::-1] == created
    assert [e["request_id"] for e in pick(normal, "admit")] == list("ZBA")
    assert pick(ar(req[::-1]), "start")[0]["members"] == ["A", "B"]


def test_timing_types_duplicates_budget_and_trial_collisions():
    from specsim.e008 import parse

    case = a1()
    assert parse(raw(case))[0]["requests"][1]["arrival_us"] == 2
    with pytest.raises(ValueError):
        load_cases(raw(case), shaped=True, extra_policies=("efficiency",))
    for value in (True, -1, 0.0, "0", None, [], {}):
        c = deepcopy(case)
        c["requests"][0]["arrival_us"] = value
        with pytest.raises(ValueError, match="arrival_us"):
            parse(raw(c))
    c = deepcopy(case)
    del c["requests"][0]["arrival_us"]
    with pytest.raises(ValueError, match="arrival_us"):
        parse(raw(c))
    with pytest.raises(ValueError):
        parse(raw(case).replace(b'"arrival_us":', b'"arrival_us": 0, "arrival_us":'))
    for c in [
        simple([], budgets=[1]),
        simple([roots(" ", 0, "")]),
        simple([roots("z", 0, ""), roots("z", 2, "")]),
    ]:
        with pytest.raises(ValueError):
            parse(raw(c))
    b = deepcopy(case)
    b["id"] += "-z"
    case["models"][0]["id"] = "z-f"
    with pytest.raises(ValueError, match="ambiguous"):
        parse(raw(case, b))


def test_first_arrival():
    from specsim.online import simulate

    req = [roots("R", 4, "z")]
    for mode, end in [("ar_single", 7), ("single", 9)]:
        options = {} if mode == "ar_single" else dict(selector="efficiency", batch_budget=1)
        stream = simulate(req, m=1, mode=mode, v=dict(kind="fixed", us=3), **options)
        assert stream[-1]["t_us"] == end and pick(stream, "start")[0]["t_us"] == 4
