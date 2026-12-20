import json
import pytest
from experiments.E011.probe import doc
from experiments.E010.generate import terms, empty
from experiments.E010.check import inputs
from experiments.E010.reference import expected
from specsim.service_plan import plans, normalize
from specsim.service_replay import replay
from specsim.online import simulate


def build(data, i=0):
    raw = json.dumps(data)
    tag, case, model = inputs(raw)[1][i]
    log = simulate(**list(plans(normalize(raw)))[i][1])
    rows, _, arrivals = expected(tag, case, model, log)
    return log, replay(log), rows, arrivals


def extra(log, obs, ref):
    from specsim.cutoff import cutoff
    from experiments.E011.cutoff import derive_cut

    info = cutoff(obs)
    assert info == derive_cut(ref)
    return info["cut_requests"], info["cut_summary"][0]


def test_legacy():
    log, obs, ref, _ = build(doc())
    assert log[-1]["t_us"] == 5 and obs["slo"][0]["unknown"] == 2
    assert all(r["overdue_pending"] for r in ref["slo_requests"])
    assert [r["ttft_us"] for r in build(doc(full=True))[1]["slo_requests"]] == [5, 10]


@pytest.mark.parametrize("f,n", [(1, 2), (5, 0), (6, 0)])
def test_wait(f, n):
    log, obs, ref, _ = build(doc(f))
    people, total = extra(log, obs, ref)
    assert total["known_miss_at_cutoff"] == n and total["unresolved"] == 2 - n
    assert obs["slo"][0]["passed"] is None and not obs["slo_tokens"]
    for r in people:
        assert r["pending_j"] == 1 and r["pending_deadline_us"] == f
        assert r["known_miss_at_cutoff"] is bool(n)
        assert r["evidence"] == ("pending" if n else "unknown")


@pytest.mark.parametrize(
    "phase,first,period,why",
    [
        ("D", 8, 1, "pending"),
        ("V", 8, 1, "pending"),
        ("D", 1, 1, "both"),
        ("V", 1, 100, "delivered"),
        ("D", 10, 100, "unknown"),
    ],
)
def test_multitoken(phase, first, period, why):
    data = doc(first)
    c = data["cases"][0]
    a = empty("A", "abc")
    a.update(drafts={"": ["a"]}, scores={"": [["a", 900]]}, budget=2)
    if phase == "V":
        a.update(private_target="ab", drafts={"": ["a"], "ab": []}, scores={"": [["a", 900]], "ab": []})
    c.update(
        d=3,
        requests=[a, empty("B", "", 0), empty("L", "a", 100)],
        budgets=[2],
        objectives={"trial": {r: terms(first, period) for r in "ABL"}},
    )
    log, obs, ref, arrived = build(data, 1)
    assert len(obs["slo_tokens"]) == 2 and arrived["unarrived_ids"] == ["L"]
    people, s = extra(log, obs, ref)
    assert people[0]["pending_j"] == 3 and people[0]["evidence"] == why
    assert people[1]["evidence"] == "zero" and s["unresolved"] == int(why == "unknown")
    assert s["known_miss_at_cutoff"] == int(why != "unknown")


def test_completed_eos():
    data = doc(full=True)
    data["cases"][0]["requests"][0]["private_target"] = "␃"
    log, obs, ref, _ = build(data)
    rows, t = extra(log, obs, ref)
    assert t["known_miss_at_cutoff"] == t["unresolved"] == 0
    assert all(r["evidence"] == "complete" and r["known_miss_at_cutoff"] is None for r in rows)
