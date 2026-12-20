"""Passive prefix deadlines, measured only at visible commits."""

from collections import defaultdict
from .experiment_config import fields, integer

BUDGET = ("first_budget_us", "period_us")
SLO = {
    "slo_tokens": "case_id request_id j delivered_us deadline_us late_us",
    "slo_requests": (
        "case_id request_id arrival_us first_budget_us period_us state count ttft_us tpot_us "
        "first_ok tpot_ok joint_ok prefix_ok first_late_j late_count max_late_us overdue_pending"
    ),
    "slo": (
        "case_id eligible completed censored_miss unknown passed prefix_rate first_n first_passed "
        "first_rate tpot_n tpot_passed tpot_rate joint_n joint_passed joint_rate"
    ),
}


def validate(ids, values):
    if not isinstance(values, dict) or set(values) != set(ids):
        raise ValueError("one deadline plan per request required")
    for rid, item in values.items():
        fields(item, rid, BUDGET, {})
        for k in BUDGET:
            integer(item[k], f"{rid}.{k}", 1)


def score(arrival, times, first, period):
    late = [max(0, t - arrival - first - i * period) for i, t in enumerate(times)]
    gaps = len(times) - 1
    span = times[-1] - times[0]
    first_ok = not late[0]
    tpot_ok = span <= period * gaps if gaps else None
    return dict(
        late=late,
        prefix_ok=not any(late),
        ttft_us=times[0] - arrival,
        tpot_us=span / gaps if gaps else None,
        first_ok=first_ok,
        tpot_ok=tpot_ok,
        joint_ok=first_ok and tpot_ok is not False,
    )


def observe(log, budgets=None):
    """Input association for unobserved arrivals belongs to the external checker."""
    arrived, stops, times = {}, {}, defaultdict(list)
    for e in log:
        rid = e["request_id"]
        if e["event"] == "arrival":
            arrived[rid] = e
        elif e["event"] == "commit":
            times[rid].extend([e["t_us"]] * len(e["tokens"]))
        elif e["event"] == "stop":
            stops[rid] = e["reason"]
    if budgets is None:
        budgets = {r: {k: e[k] for k in BUDGET} for r, e in arrived.items()}
    validate(arrived, budgets)
    key, end = log[0]["case_id"], log[-1]
    tokens, requests = [], []
    for r, e in arrived.items():
        f, p = (budgets[r][k] for k in BUDGET)
        s, stamps = e["t_us"], times[r]
        done = stops[r] in ("eos", "limit")
        row = dict(
            case_id=key,
            request_id=r,
            arrival_us=s,
            **budgets[r],
            count=len(stamps),
            first_ok=None,
            ttft_us=None,
            tpot_us=None,
            tpot_ok=None,
            prefix_ok=None,
            joint_ok=None,
        )
        late = []
        if stamps:
            scorecard = score(s, stamps, f, p)
            late = scorecard.pop("late")
            row.update(scorecard)
            tokens.extend(
                dict(
                    case_id=key,
                    request_id=r,
                    j=i + 1,
                    delivered_us=t,
                    deadline_us=s + f + i * p,
                    late_us=late[i],
                )
                for i, t in enumerate(stamps)
            )
        if not e["limit"]:
            state = "zero"
        elif done:
            state = "complete"
        else:
            state = "censored_miss" if any(late) else "unknown"
            row.update(prefix_ok=False if any(late) else None, joint_ok=None, tpot_ok=None, tpot_us=None)
        row.update(
            state=state,
            first_late_j=next((i for i, v in enumerate(late, 1) if v), None),
            late_count=sum(x > 0 for x in late),
            max_late_us=max(late, default=0),
            overdue_pending=not done and end["t_us"] > s + f + len(stamps) * p,
        )
        requests.append(row)
    positive = [r for r in requests if r["state"] != "zero"]
    n = len(positive)
    valid = end["covered"]
    ok = sum(r["prefix_ok"] is True for r in positive) if valid else None
    summary = dict(case_id=key, eligible=n, passed=ok, prefix_rate=ok / n if valid and n else None)
    for state, column in (
        ("complete", "completed"),
        ("censored_miss", "censored_miss"),
        ("unknown", "unknown"),
    ):
        summary[column] = sum(r["state"] == state for r in positive)
    for metric in ("first", "tpot", "joint"):
        values = [r[metric + "_ok"] for r in positive if r[metric + "_ok"] is not None]
        summary[metric + "_n"] = len(values)
        summary[metric + "_passed"] = sum(values) if valid else None
        summary[metric + "_rate"] = sum(values) / len(values) if valid and values else None
    return dict(slo_tokens=tokens, slo_requests=requests, slo=[summary])


FORECAST = (
    "case_id decision_id t_us a chosen C H score request_id rank j deadline_us "
    "scored predicted_us late_us actual_us error_us outcome"
)


def forecasts(log):
    import json

    who, delivered = {}, defaultdict(list)
    for e in log:
        if e["event"] == "arrival":
            who[e["rank"]] = e["request_id"]
        if e["event"] == "commit":
            delivered[e["request_id"]].extend([e["t_us"]] * len(e["tokens"]))
    for d in log:
        if d["event"] != "decision":
            continue
        for q in d["offers"]:
            for p in q.get("people", ()):
                r = who[p["rank"]]
                chosen = d["a"] == q["a"]
                actual = error = outcome = None
                if chosen:
                    if p["j"] > len(delivered[r]):
                        outcome = "censored"
                    else:
                        actual = delivered[r][p["j"] - 1]
                        error = actual - p["predicted_us"]
                        if actual > p["deadline_us"]:
                            outcome = "late" if p["late_us"] else "false_on_time"
                        else:
                            outcome = "false_late" if p["late_us"] else "on_time"
                yield dict(
                    case_id=d["case_id"],
                    decision_id=d["decision_id"],
                    t_us=d["t_us"],
                    a=q["a"],
                    chosen=chosen,
                    C=q["C"],
                    H=q["H"],
                    score=json.dumps(q["score"], separators=(",", ":")),
                    request_id=r,
                    **p,
                    actual_us=actual,
                    error_us=error,
                    outcome=outcome,
                )
