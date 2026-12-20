from dataclasses import FrozenInstanceError, fields
import json
from pathlib import Path

import pytest

from specsim.e006 import trials
from specsim.e008 import parse
from specsim.online import simulate


def first():
    return next(p for p in trials(parse(Path("experiments/E008/cases.json").read_bytes()))
                if p["case_id"] == "n7t11-base-efficiency-B9")


def events(trace, name):
    return [e for e in trace if e["event"] == name]


def test_original():
    stream = simulate(**first())
    assert stream[-1]["t_us"] == 46 and not events(stream, "decision")


def test_action_changes_work():
    histories = []
    for a, t, sizes in [(7, 46, [2, 9]), (6, 35, [2, 8, 1])]:
        jobs, seen = [], []

        def choose(s):
            seen.append(s)
            return a if s.time == 11 else s.u

        stream = simulate(**first(), admission=choose, registrations=jobs)
        assert stream == simulate(**first(), admission=choose, reverse=True)
        decisions = events(stream, "decision")
        histories.append(stream[:decisions[1]["seq"]-1])
        assert [d["next_step"] for d in decisions] == list(range(1, len(sizes)+1))
        assert [len(e["members"]) for e in events(stream, "start") if e["stage"] == "D"] == sizes
        assert len(jobs) == 2*len(sizes) and t == stream[-1]["t_us"]
        assert [(j["work_id"], j["t_us"]) for j in jobs] == [
            (j["work_id"], j["t_us"]) for j in events(stream, "start")]
        assert [e["execution"]["P"] for e in events(stream, "start")
                if e["stage"] == "V"] == ([4, 16] if a == 7 else [4, 8, 1])
        assert decisions[1]["deferred"] == ([] if a == 7 else ["L6"])
        assert seen[1].u == 7 and seen[1].r == 2
        assert {f.name for f in fields(seen[0])} == {"r", "m", "q", "prior", "time", "ar", "prices"}
        with pytest.raises(FrozenInstanceError):
            seen[0].m = 3
        if a == 6:
            assert seen[2].prior == (1,)
    assert histories[0] == histories[1]


@pytest.mark.parametrize("a", [0, -1, 3, 1.0, True, None, ["S"], (1, 1)])
def test_illegal(a):
    log, jobs = [], []
    with pytest.raises(ValueError, match="admission"):
        simulate(**first(), admission=lambda s: a, registrations=jobs, events=log)
    assert events(log, "enqueue") and not (jobs or events(log, "admit") or events(log, "decision"))


def req(r, at, n):
    return dict(id=r, arrival_us=at, limit=n, private_target="z"*n)


def test_future_and_frozen():
    def sample(future):
        return simulate([req("R", 0, 3)] + future, m=1, mode="ar_single", admission="fill")

    x, y = sample([]), sample([req("S", 7, 1), req("Z", 7, 0)])
    assert x[:next(i for i,e in enumerate(y) if e["t_us"] == 7)] == [e for e in y if e["t_us"] < 7]
    assert [(e["t_us"], e["a"], e["u"], e["deferred"]) for e in events(y, "decision")] == [
        (0, 1, 1, []), (5, 0, 0, []), (10, 0, 0, []), (15, 1, 1, [])]
    late = sample([req("L", 10**12, 1)])
    assert late[-1]["t_us"] == 10**12+5 and len(late) == len(sample([req("L", 100, 1)]))


def test_empty_and_cutoff():
    for seq in [[], [req("Z", 9, 0)]]:
        assert not events(simulate(seq, mode="ar_single", admission="fill"), "decision")
    log = simulate([req("R", 0, 1), req("T", 2, 1), req("N", 3, 1)],
                   selector="global", batch_budget=1, admission="fill")
    assert [e["request_id"] for e in events(log, "arrival")] == ["R", "T"]
    assert len(events(log, "decision")) == len(events(log, "admit")) == 1
    assert log[-1]["t_us"] == 2 and not log[-1]["covered"]


def test_plan():
    from specsim.admission_plan import parse_plan, plans

    doc = dict(version=2, rules=["fill"], cases=json.loads(Path("experiments/E008/mixed.json").read_bytes())["cases"])
    assert len(list(plans(parse_plan(json.dumps(doc))))) == 6
    for bad in [[], ["fill", "fill"], ["x"], [{"cap": True}], ["fill", {"cap": 4}]]:
        with pytest.raises(ValueError):
            parse_plan(json.dumps(dict(doc, rules=bad)))
