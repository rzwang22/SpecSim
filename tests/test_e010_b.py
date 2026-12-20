from dataclasses import fields, FrozenInstanceError
from copy import deepcopy
import pytest

from specsim.online import simulate
from test_e010_a import budget
from test_e009_a import events

RATE = dict(kind="bucket", a=1, b=2, fallback_us=3, buckets=[1, 2, 4, 8, 16])


def four(later=False, ar=False):
    specs = [
        dict(
            id=r,
            arrival_us=5 if later and r != "A" else 0,
            limit=2 if later and r == "A" else 1,
            method="tree",
            private_target="ab",
            drafts={"": [], "a": []},
        )
        for r in "ABCD"
    ]
    opts = dict(mode="ar_single") if ar else dict(batch_budget=8, selector="trim")
    return dict(
        requests=specs,
        m=4,
        v=RATE,
        **opts,
        deadlines={r: budget(20) if r != "A" else budget(5, 6) if later else budget(6) for r in "ABCD"},
    )


def act(log):
    return [e["a"] for e in events(log, "decision")]


@pytest.mark.parametrize(
    "later,ar,rule,expected",
    [
        (False, False, "deadline", [1, 3]),
        (False, False, "first_only", [1, 3]),
        (False, True, "deadline", [2, 2]),
        (False, True, "first_only", [2, 2]),
        (True, False, "deadline", [1, 0, 3]),
        (True, False, "first_only", [1, 3]),
        (True, False, "split", [1, 3]),
        (False, False, "split", [4]),
    ],
)
def test_choice(later, ar, rule, expected):
    cfg = four(later, ar)
    jobs = []
    log = simulate(**cfg, admission=rule, registrations=jobs)
    assert log == simulate(**cfg, admission=rule, reverse=True)
    assert act(log) == expected
    assert len(jobs) == len(expected) * (1 if ar else 2)
    assert [j["work_id"] for j in jobs] == [j["work_id"] for j in events(log, "start")]
    if rule != "split" and not ar:
        step = events(log, "decision")[int(later)]
        assert all(len(o["people"]) == 4 for o in step["offers"])
        score = [o["score"] for o in step["offers"]]
        if not later:
            assert score == [[0, 0, 16, -1], [1, 1, 14, -2], [1, 5, 16, -3], [1, 5, 11, -4]]
        else:
            assert score[-1] == ([1, 5, 11, -3] if rule == "deadline" else [0, 0, 11, -3])


def test_multiple():
    cfg = four(True)
    cfg["requests"][0].update(
        limit=3, private_target="abc", drafts={"": ["a"], "ab": []}, scores={"": [["a", 900]]}
    )
    log = simulate(**cfg, admission="deadline")
    p = events(log, "decision")[1]["offers"][0]["people"][0]
    assert events(log, "commit")[0]["tokens"] == ["a", "b"]
    assert (p["j"], p["deadline_us"]) == (3, 17)


def test_frozen_and_pure(monkeypatch):
    from specsim import admission

    cfg = four()
    jobs, seen = [], []

    def force(s):
        assert {f.name for f in fields(s)} == {
            "r",
            "m",
            "u",
            "q",
            "prior",
            "time",
            "ar",
            "prices",
            "participants",
        } - {"u"}
        assert len(s.participants) == s.r + s.u
        for p in s.participants:
            assert {f.name for f in fields(p)} == {"rank", "s", "c", "first_budget_us", "period_us"}
            with pytest.raises(FrozenInstanceError):
                p.c = 1
        count = len(jobs)
        for _ in range(3):
            seen.append(admission.deadline(s, None).a)
        assert len(jobs) == count
        return seen[-1]

    log = simulate(**cfg, admission=force, registrations=jobs)
    assert act(log) == [1, 3] and seen == [1] * 3 + [3] * 3
    normal = simulate(**cfg, admission="deadline")
    original = admission.offers
    monkeypatch.setattr(admission, "offers", lambda *a: original(*a)[::-1])
    assert normal == simulate(**cfg, admission="deadline")
    assert events(log, "start") == events(normal, "start")


@pytest.mark.parametrize("change", ["future", "deadline", "closed", "draft", "target"])
def test_isolation(change):
    cfg = four(True)
    log = simulate(**cfg, admission="deadline")
    altered = deepcopy(cfg)
    if change == "deadline":
        altered["deadlines"]["B"] = budget(1)
    elif change == "future":
        altered["requests"][-1]["arrival_us"] = 90
    elif change == "closed":
        altered["requests"] = altered["requests"][:1]
        altered["deadlines"] = {"A": budget(5, 6)}
    elif change == "draft":
        altered["requests"][0].update(drafts={"": ["a"], "a": []}, scores={"": [["a", 900]]})
    else:
        altered["requests"][0].update(private_target="xb", drafts={"": [], "x": []})
    other = simulate(**altered, admission="deadline")
    assert events(other, "decision")[0] == events(log, "decision")[0]
    if change in ("future", "deadline", "closed"):
        assert [e for e in log if e["t_us"] < 5] == [e for e in other if e["t_us"] < 5]
    else:
        assert next(a["event"] for a, b in zip(log, other) if a != b) == change + "_read"


def test_prediction_link():
    from specsim.service import forecasts
    from experiments.E009.generate import matrix

    cfg = matrix()["c4"]["cases"][0]
    terms = {s["id"]: budget(19, 19) for s in cfg["requests"]}
    terms["L"] = budget(40)
    log = simulate(
        cfg["requests"],
        m=9,
        batch_budget=9,
        selector="efficiency",
        v=RATE,
        deadlines=terms,
        admission="deadline",
    )
    late = [r for r in forecasts(log) if r["request_id"] == "L"]
    assert all(r["actual_us"] is None and r["outcome"] is None for r in late if not r["chosen"])
    assert [(r["predicted_us"], r["actual_us"], r["outcome"]) for r in late if r["chosen"]] == [
        (43, 62, "false_on_time"),
        (62, 62, "late"),
        (62, 62, "late"),
    ]


def test_cutoff():
    from specsim.service import forecasts

    cfg = four()
    cfg["requests"][0]["drafts"] = {}
    log = simulate(**cfg, admission="deadline")
    assert act(log) == [1] and log[-1]["t_us"] == 2
    assert {r["outcome"] for r in forecasts(log) if r["chosen"]} == {"censored"}
