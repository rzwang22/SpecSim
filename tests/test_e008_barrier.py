import simpy
import pytest

from experiments.E008.fixtures import barrier, gaps, roots, sd
from specsim.online import simulate
from specsim.policies import POLICIES
from specsim.pricing import Priced
from test_e008_arrivals import pick


def test_b1_frozen_all_stages():
    for t in (1, 2, 3, 5, 7, 10, 12, 14, 15):
        events = sd(barrier(t))
        assert events == sd(barrier(t), reverse=True)
        assert [e["t_us"] for e in pick(events, "arrival")] == sorted([0, t, 14])
        assert [(e["stage"], e["t_us"]) for e in pick(events, "start")[:4]] == list(
            zip("DXVY", [0, 2, 5, 10])
        )
        assert [e["t_us"] for e in pick(events, "admit")] == [0, 14, 28]
        assert [e["t_us"] for e in pick(events, "stop")] == [28, 28, 42]
        assert [e["t_us"] for e in pick(events, "commit")] == [14, 28, 28, 42]
        assert ["".join(e["members"]) for e in pick(events, "start")[::4]] == (
            ["R", "RS", "T"] if t <= 14 else ["R", "RT", "S"]
        )


def test_actual_timeout_registration_on_both_sides_of_release(monkeypatch):
    seen = []
    timer = simpy.Environment.timeout

    def spy(env, delay, value=None):
        if env.now + delay == 10:
            seen.append("work" if value is None else "arrival")
        return timer(env, delay, value)

    monkeypatch.setattr(simpy.Environment, "timeout", spy)
    assert sd(barrier()) == sd(barrier(), reverse=True)
    assert seen == ["arrival", "work", "work", "arrival"]


@pytest.mark.parametrize("draft", [True, False])
def test_gap_collects_boundary_but_no_future(draft):
    t = 2 if draft else 14
    events = sd(gaps(draft))
    assert events == sd(gaps(draft), reverse=True)
    assert events[-1]["t_us"] == t and not events[-1]["covered"]
    assert [e["request_id"] for e in pick(events, "arrival")] == list("RQWTZ")
    assert [e["request_id"] for e in pick(events, "admit")] == ["R", "Q"]
    stops = {e["request_id"]: e["reason"] for e in pick(events, "stop")}
    assert stops["Z"] == "limit" and stops["T"] == stops["W"] == "scenario_uncovered"
    assert stops["Q"] == ("scenario_uncovered" if draft else "limit")
    if not draft:
        assert [(e["t_us"], e["prefix"]) for e in pick(events, "commit")] == [(14, "a"), (14, "q")]
    assert sum(e["duration_us"] for e in pick(events, "start")) == t


def test_high_slot_earlier_rank():
    z, a = roots("Z", 0, "zzz"), roots("A", 1, "aaa")
    z["drafts"]["z"], z["scores"]["z"] = ["zz"], [["zz", 900]]
    a["drafts"][""], a["scores"][""] = ["a"], [["a", 900]]
    for p in ("round_robin", "global", "progress", "trim", "efficiency"):
        ev = simulate(
            [a, roots("P", 0, "p"), z], m=2, selector=p, batch_budget=3, v={"kind": "fixed", "us": 5}
        )
        assert pick(ev, "step")[1]["slots"]["A"] == ["A", "Z"]
        assert pick(ev, "select")[1]["picks"][0]["request_id"] == "Z"


def test_runtime_visibility_and_split_histories(monkeypatch):
    from specsim.engine import Engine
    from specsim.batch_data import Member

    clock, observations = [], []
    begin, init = Engine.run, Member.__init__
    rule = POLICIES["efficiency"].plan

    def online(engine):
        clock.append(engine.env)
        return begin(engine)

    def received(member, spec, *args, **kwargs):
        assert clock[-1].now == spec["arrival_us"]
        init(member, spec, *args, **kwargs)

    class Target(str):
        def __getitem__(self, i):
            observations.append(("V", clock[-1].now))
            return super().__getitem__(i)

    class Draft(dict):
        def __getitem__(self, k):
            observations.append(("D", clock[-1].now))
            return super().__getitem__(k)

    def inspect(view, prices):
        observations.append(("select", clock[-1].now))
        if clock[-1].now == 2:
            assert [o.request_id for o in view.offers] == ["R"]
            assert view.__slots__ == ("budget", "offers")
            assert set(view.offers[0].__slots__) == set(
                "request_id arrival root remaining round_id producer cap goal phase_cap options".split()
            )
        return rule(view, prices)

    monkeypatch.setattr(Engine, "run", online)
    monkeypatch.setattr(Member, "__init__", received)
    monkeypatch.setitem(POLICIES, "efficiency", Priced(inspect))
    streams = []
    for arrival, target in [(10, "ab"), (12, "ab"), (10, "xb")]:
        c = barrier(arrival)
        c["requests"][0].update(private_target=Target(target), drafts=Draft({"": [], "a": [], "x": []}))
        registrations = []
        observations.clear()
        events = sd(c, registrations=registrations)
        assert observations[:3] == [("D", 2), ("select", 2), ("V", 10)]
        streams.append((events, registrations))
    for i, kind in ((1, "arrival"), (2, "target_read")):
        a, b = streams[0][0], streams[i][0]
        cut = next(j for j, (x, y) in enumerate(zip(a, b)) if x != y)
        assert a[cut]["event"] == kind and a[cut]["t_us"] == 10
        assert [r for r in streams[0][1] if r["t_us"] < 10] == [r for r in streams[i][1] if r["t_us"] < 10]
