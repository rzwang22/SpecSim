"""Observations at a cutoff. Stopping a simulation never imputes a delivery."""

from .service import observe


def outcomes(log):
    t = log[-1]["t_us"]
    stops = {e["request_id"]: e for e in log if e["event"] == "stop"}
    people = {}
    visible = observe(log)
    for x in visible["slo_requests"]:
        i = x["request_id"]
        end = stops[i]
        done = x["state"] == "complete"
        state = x["state"]
        first = x["first_late_j"]
        overdue = x["overdue_pending"] and state != "zero"
        if done:
            state = "pass" if x["prefix_ok"] else "late"
        elif overdue:
            state = "censored_miss"
            first = first or x["count"] + 1
        people[i] = dict(
            state=state,
            count=x["count"],
            first_late=first,
            overdue=overdue,
            max_late=x["max_late_us"],
            ttft=x["ttft_us"],
            observed=end["t_us"] - x["arrival_us"],
            response=(end["t_us"] - x["arrival_us"]) if done else None,
        )
    n = dict(
        observed=len(people),
        eligible=sum(x["state"] != "zero" for x in people.values()),
        ttft=sum(x["ttft"] is not None for x in people.values()),
        complete=sum(x["response"] is not None for x in people.values()),
    )
    return dict(
        n=n,
        people=people,
        cutoff=t,
        physical=max((e["t_us"] for e in log if e["event"] == "release"), default=0),
    )
