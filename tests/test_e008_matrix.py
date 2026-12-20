import json
from pathlib import Path

from experiments.E008.fixtures import inputs
from specsim.e006 import trials
from specsim.online import simulate


def trial(case, model, policy, budget=None):
    p = next(
        p
        for p in trials([case])
        if p["v"] == {k: v for k, v in model.items() if k != "id"}
        and p.get("selector") == policy
        and p.get("batch_budget") == budget
    )
    return simulate(**p)


def measure(events):
    from specsim.flow_metrics import measure

    return measure(events)


def test_reversal_and_counterfactual_fees():
    cases = inputs()
    assert len(list(trials(cases))) == 270
    for case in cases:
        if case["id"] not in ("n7t11", "n7t12"):
            continue
        t = case["requests"][-1]["arrival_us"]
        for i, model in enumerate(case["models"]):
            for who, expected, wait in [
                ("efficiency", (46, 32, 35)[i] if t == 11 else 37, 0 if t == 11 else 6),
                ("trim", 38, 19 - t),
                (None, 32, 15 - t),
            ]:
                stream = trial(case, model, who, 9 if who else None)
                assert stream[-1]["t_us"] == expected
                shapes = [e["execution"] for e in stream if e["event"] == "start" and e["stage"] == "V"]
                assert sum(s["L"] for s in shapes) == 13
                if who == "efficiency":
                    assert [s["P"] for s in shapes] == ([4, (16, 9, 9)[i]] if t == 11 else [4, 2, 8])
                    assert sum(s["penalty_us"] for s in shapes) == (3 if i == 2 and t == 11 else 0)
                data = measure(stream)
                row = data["requests"]["L0"]
                assert row["ttft_decode_us"] == expected - t and row["wait_us"] == wait
                assert data["summary"]["output_tokens"] == 13
                if who == "efficiency" and t == 11 and i == 0:
                    assert data["requests"]["R"]["tpot_decode_us"] == 17.5
                    assert [r["gap_us"] for r in data["tokens"] if r["request_id"] == "R"] == [None, 0, 35]
                if who == "trim":
                    assert data["requests"]["S"]["tpot_decode_us"] == 0


def test_budget_controls_and_idle():
    (case,) = inputs("budgets")
    assert len(list(trials([case]))) == 48
    fixed, _, buckets = case["models"]
    assert trial(case, buckets, None)[-1]["t_us"] == 18
    for p, expected in [("trim", [26, 23, 24]), ("efficiency", [26, 23, 23])]:
        assert [trial(case, buckets, p, b)[-1]["t_us"] for b in (2, 4, 6)] == expected
        data = measure(trial(case, fixed, p, 6))
        assert data["summary"]["idle_us"] == 4 and data["summary"]["drain_us"] == 18


def test_integrals_shift_queue_and_response():
    a, shifted, b = inputs("edges")[:3]
    for case, idle in ((a, 10), (shifted, 23)):
        data = measure(trial(case, case["models"][0], None))
        s = data["summary"]
        assert [
            s[k]
            for k in (
                "idle_us",
                "active_span_us",
                "queue_area_us",
                "system_area_us",
                "wait_us_n",
                "wait_us_p50",
                "wait_us_p95",
                "peak_queue",
            )
        ] == [idle, 35, 17, 57, 5, 3, 9, 2]
        for k, expected in [("ttft_decode_us", [5, 8, 10, 14, 5]), ("e2e_us", [15, 8, 15, 14, 5])]:
            assert [data["requests"][r][k] for r in "RSTUP"] == expected
    s = measure(trial(b, b["models"][0], "efficiency", 2))["summary"]
    assert (s["queue_area_us"], s["system_area_us"]) == (18, 74)


def test_censoring_zero_and_late_tail():
    cases = inputs("edges")
    for case in cases[5:9]:
        data = measure(trial(case, case["models"][0], "efficiency", case["budgets"][0]))
        s = data["summary"]
        assert s["tokens_per_s"] is None and s["tpot_decode_us_mean"] is None
        if s["covered"]:
            assert s["active_span_us"] == 0 and s["e2e_us_n"] == 0
        else:
            w = data["requests"]["W"]
            assert w["wait_us"] is None and w["censored_wait_us"] == s["drain_us"] - 1
            assert "N" not in data["requests"]
            assert data["requests"]["R"]["e2e_us"] is None
    tail = measure(trial(cases[9], cases[9]["models"][0], None))["summary"]
    assert (tail["active_span_us"], tail["drain_us"], tail["idle_us"]) == (5, 20, 15)


def test_heterogeneous_stream():
    (case,) = inputs("mixed")
    outputs = []
    for plan in trials([case]):
        stream = simulate(**plan)
        s = measure(stream)["summary"]
        assert s["peak_queue"] >= 6 and s["idle_us"] > 1000 and s["e2e_us_n"] == 36
        assert any(e["event"] == "stop" and e["reason"] == "eos" for e in stream)
        if "selector" in plan:
            assert any(e["event"] == "draft_read" and e["snapshot"]["prefix"] and e["nodes"] for e in stream)
        outputs.append({e["request_id"]: e["prefix"] for e in stream if e["event"] == "stop"})
    assert all(out == outputs[0] for out in outputs)


def test_all_zero_legacy(tmp_path):
    from experiments.E008.compat import compare
    from specsim.e008 import parse

    plans = list(trials(parse(Path("experiments/E008/zero.json").read_bytes())))
    assert len(plans) == 252
    with (
        (tmp_path / "events.jsonl").open("w") as events,
        (tmp_path / "registrations.jsonl").open("w") as regs,
    ):
        for plan in plans:
            calls = []
            for e in simulate(**plan, registrations=calls):
                print(json.dumps(e), file=events)
            for i, r in enumerate(calls, 1):
                print(json.dumps(dict(case_id=plan["case_id"], seq=i, **r)), file=regs)
    report = compare(tmp_path)
    assert report["different_events"] == report["different_registrations"] == 0


def test_per_condition_denominators_and_best_fixed_reference():
    from specsim.flow_analysis import analyze

    for name in ("cases", "budgets", "edges"):
        cases = inputs(name)
        streams = {p["case_id"]: simulate(**p) for p in trials(cases)}
        data = analyze(cases, streams, {k: measure(v)["summary"] for k, v in streams.items()})
        if name == "cases":
            assert len(data["members"]) == 270 and len(data["pairs"]) == 315
            assert all(r["common_n"] == r["valid_n"] == 1 for r in data["counts"])
            assert [
                r["span_delta_us"]
                for r in data["pairs"]
                if r["reference"] == "trim" and r["model"] == "base" and r["group"] in ("n7t11", "n7t12")
            ] == [8, -1]
        elif name == "budgets":
            assert sum(r["ar_reused"] for r in data["members"]) == 6
            rows = [r for r in data["best"] if r["model"] == "small"]
            assert [r["vs_best_us"] for r in rows] == [3, 0, 0]
            assert all(r["best_budgets"] == "[4]" for r in rows)
        else:
            for r in data["pairs"]:
                if r["group"] in ("draftgap", "targetgap", "zeros", "empty"):
                    assert r["speedup"] is None and r["span_delta_us"] is None and r["reason"]
