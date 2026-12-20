"""C. Check contracts from events alone, including coherent suboptimal decisions."""
import csv
from copy import deepcopy

import pytest

from specsim.shape_tables import tables
from test_e007_rule import CONFIG, decisions, run


@pytest.mark.parametrize("change", [
    "numerator", "step_us", "V_us", "fallback", "P", "penalty_us", "skip", "extra",
    "order", "clip", "choice", "policy", "early", "skip_D", "second_charge", "padding_read",
    "padding_output", "actual_price", "input_order", "hidden", "future", "quote_elsewhere",
    "ghost_charge", "selection_score", "same_price", "approval", "extra_token",
])
def test_adversarial_logs(change):
    events = run("main", "bucket2")
    a = decisions(events)[0]
    select = next(e for e in events if e["event"] == "select")
    v = next(e for e in events if e["event"] == "start" and e["stage"] == "V")
    q = a["quotes"][1]
    if change in q:
        q[change] = q[change] + 1
    elif change == "skip":
        a["quotes"].pop(0)
    elif change == "extra":
        a["quotes"].append(q.copy())
    elif change == "order":
        a["order"].reverse()
    elif change == "clip":
        a["clipped"].append(["R", "ab"])
    elif change == "choice":
        a["chosen"] = True
    elif change == "policy":
        select["policy"] = "trim"
    elif change == "early":
        i = events.index(select)
        events[i], events[i-1] = events[i-1], events[i]
    elif change == "skip_D":
        events = [e for e in events if e["stage"] != "D"]
    elif change == "second_charge":
        events.insert(events.index(v)+1, deepcopy(v))
    elif change.startswith("padding"):
        events = run("main", "bucket2", "trim")
        kind = "target_read" if change == "padding_read" else "commit"
        i = next(i for i,e in enumerate(events) if e["event"] == kind)
        events.insert(i, deepcopy(events[i]))
    elif change == "actual_price":
        v["duration_us"] += 1
    elif change == "input_order":
        v["inputs"].reverse()
    elif change == "hidden":
        select["private_target"] = "abc"
    elif change == "future":
        next(e for e in events if e["event"] == "draft_read")["future_tree"] = ["ab"]
    elif change == "quote_elsewhere":
        v["analysis"] = deepcopy(a)
    elif change == "ghost_charge":
        select["penalty_us"] = 999
    elif change == "selection_score":
        select["picks"][0]["score"] += 1
    elif change == "same_price":
        # Root and EOS-only have the same proxy and price. Do not reward EOS.
        events = run("eos", "fixed")
        decisions(events)[0]["quotes"][1]["numerator"] += 1
    elif change == "approval":
        events[0]["accept_length"] = 2
    else:
        next(e for e in events if e["event"] == "pending")["target_token"] = "x"
    for i, e in enumerate(events, 1):
        e["seq"] = i
    with pytest.raises(ValueError):
        tables(events)


def test_replace_with_a_wholly_consistent_but_suboptimal_stream():
    events = run("main", "bucket2", "trim")
    correct = decisions(run("main", "bucket2"))[0]
    for e in events:
        if "policy" in e:
            e["policy"] = "efficiency"
    a = decisions(events)[0]
    a["quotes"] = correct["quotes"]
    assert a["chosen"] == 4 and correct["chosen"] == 2
    with pytest.raises(ValueError):
        tables(events)


def test_offline_rebuild_without_execution_or_policies(tmp_path, monkeypatch):
    from specsim import e006, e007, policies
    from specsim.engine import Engine
    from experiments.E007.contrast import contrast

    out = tmp_path / "output"
    e007.run(CONFIG, out)

    def forbidden(*a, **kw):
        raise AssertionError("execution dependency")

    monkeypatch.setattr(Engine, "run", forbidden)
    monkeypatch.setattr(e006, "simulate", forbidden)
    monkeypatch.setattr(policies, "POLICIES", {})
    e006.rebuild(out / "events.jsonl", tmp_path / "rebuilt")
    files = list((tmp_path / "rebuilt").glob("*.csv"))
    assert len(files) == 6
    for f in files:
        assert f.read_bytes() == (out / f.name).read_bytes()
    contrast(CONFIG, out)
    with (out / "contrasts.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 43
    indexed = {r["case_id"]: r for r in rows}
    main = indexed["main-bucket2-efficiency-B6"]
    assert main["vs_trim_us"] == "-1" and main["vs_ar_us"] == "3"
    assert indexed["low-exact2-efficiency-B6"]["vs_trim_us"] == "3"
    assert sum(r["status"] == "gap" for r in rows) == 2
    assert sum(r["status"] == "zero" for r in rows) == 2
    assert sum(r["ar_reused"] == "True" for r in rows) == 6
    assert all(not r["vs_trim_us"] for r in rows if r["status"] in ("zero", "gap"))


@pytest.mark.parametrize("event,field", [
    ("arrival", "next_tokens"), ("prepared", "private_target"), ("step", "next_batch"),
    ("ready", "answer"), ("complete", "bill_us"), ("release", "analysis"),
    ("commit", "drafts"), ("sync", "shadow_cost"),
])
def test_no_undeclared_decision_sources_or_charges(event, field):
    events = run("main", "exact2")
    next(e for e in events if e["event"] == event)[field] = ["later"]
    with pytest.raises(ValueError):
        tables(events)


def test_measured_fallback_and_opaque_future():
    calls = []
    class Guard(dict):
        def get(self, root, default=None):
            calls.append(root)
            return super().get(root, default)

    from specsim.batches import simulate
    r = dict(id="x", limit=2, method="tree", private_target="ab",
             drafts=Guard({"": ["a"], "a": ["az"]}),
             scores=Guard({"": [["a", 1000]], "a": [["az", 999]]}))
    events = simulate([r], batch_budget=2, selector="efficiency",
                      v=dict(kind="bucket", buckets=[1], fallback_us=1))
    assert decisions(events)[0]["chosen"] == 1
    assert not set(calls).difference({""})
    total = tables(events)["summary"][0]
    assert (total["V_fallbacks"], total["V_penalty_us"], total["drain_us"]) == (1, 1, 8)
