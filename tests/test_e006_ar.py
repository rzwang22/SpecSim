import pytest

from e006_probe import b1
from specsim.batch_stats import replay
from specsim.batches import simulate
from specsim.budget_tables import project


@pytest.mark.parametrize("mode,calls,stops", [("ar", 8, [35, 40]), ("ar_single", 4, [20, 20])])
def test_b1_same_targets_different_admission(mode, calls, stops):
    specs = b1()["requests"]
    events = simulate(specs, mode=mode, m=2)
    works, steps, requests, total = replay(events)
    assert [r["output"] for r in requests] == ["abcd", "uvwx"]
    assert [r["stop_us"] for r in requests] == stops
    assert total["rows"] == 8 and total["V_calls"] == len(steps) == len(works) == calls
    assert total["V_busy_us"] == total["drain_us"] == 5 * calls
    if mode == "ar_single":
        assert total["mean_completion_us"] == 20
        assert [r["first_commit_us"] for r in requests] == [5, 5]
        assert project(events)["summary"][0]["policy"] == mode
    assert [replay(simulate(specs, selector=p, batch_budget=6, m=2))[3]["drain_us"]
            for p in b1()["policies"]] == [14, 21, 21]


class Request(dict):
    def get(self, key, default=None):
        if key in ("drafts", "scores"):
            pytest.fail("AR requested draft-side data")
        return super().get(key, default)


def members():
    return [Request(id=rid, limit=n, private_target=target) for rid, n, target in
            [("P", 4, "␃zz"), ("Q", 3, "abc"), ("T", 2, "xy")]]


@pytest.mark.parametrize("zero", [True, False])
def test_fifo_eos_replacement_and_busy_time(zero):
    specs = members()
    if zero:
        specs.append(Request(id="Z", limit=0, private_target=""))
    registered = []
    events = simulate(iter(specs), m=2, mode="ar_single", x=2, y=3, registrations=registered)
    works, _, rows, total = replay(events)
    assert [r["stop_us"] for r in rows] == [5, 15, 15] + ([0] if zero else [])
    assert total["mean_completion_us"] == 35/len(rows)
    assert [r["first_commit_us"] for r in rows[:3]] == [5, 5, 10]
    assert [r["last_commit_us"] for r in rows[:3]] == [5, 15, 15]
    assert rows[2]["wait_us"] == rows[2]["admit_us"] == 5
    assert rows[0]["slot"] == rows[2]["slot"] == 0 and rows[0]["stop_reason"] == "eos"
    assert [(r["stage"], r["t_us"]) for r in registered] == [("V", 0), ("V", 5), ("V", 10)]
    assert len(works) == total["V_calls"] == 3 and total["V_busy_us"] == 15
    assert not any(e["event"] in ("draft_read", "select", "sent", "returned", "swap") for e in events)
    starts = [e for e in events if e["event"] == "start"]
    assert ["".join(e["members"]) for e in starts] == ["PQ", "TQ", "TQ"]
    assert all(e["rows"] == 2 and all(i["rows"] == 1 and not i["selected"] and
               i["producer"] is None for i in e["inputs"]) for e in starts)
    assert all(len(e["tokens"]) == 1 for e in events if e["event"] == "commit")


def test_ar_gap_and_empty_do_not_report_mean():
    specs = members()
    specs[1]["private_target"] = "a"
    _, _, rows, total = replay(simulate(specs, mode="ar_single", m=2))
    assert not total["covered"] and total["mean_completion_us"] is None
    assert total["drain_us"] == 10 and total["rows"] == 4
    assert rows[1]["gap_offset"] == 1 and rows[2]["output"] == "x"
    assert replay(simulate([], mode="ar_single"))[3]["mean_completion_us"] is None
