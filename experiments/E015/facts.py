"""Separate stdlib cutoff reference. For controlled inputs also bind limits and targets."""


def independent(events, requests=None):
    t = events[-1]["t_us"]
    people = {}
    physical = 0
    for e in events:
        if e["event"] == "release":
            physical = e["t_us"]
        if e["event"] != "arrival":
            continue
        i = e["request_id"]
        local = [x for x in events if x["request_id"] == i]
        (end,) = [x for x in local if x["event"] == "stop"]
        stamps = [
            (x["t_us"] - e["t_us"], p) for x in local if x["event"] == "commit" for p in x["tokens"]
        ]
        text = "".join(p for _, p in stamps)
        if requests is not None:
            (arg,) = [r for r in requests if r["id"] == i]
            if arg["limit"] != e["limit"] or not arg["private_target"].startswith(text):
                raise ValueError("binding")
        if text != end["prefix"] or len(text) > e["limit"] or "␃" in text[:-1]:
            raise ValueError("delivery")
        due = lambda k: e["first_budget_us"] + e["period_us"] * k
        lat = end["t_us"] - e["t_us"]
        late = [max(0, v - due(j)) for j, (v, _) in enumerate(stamps)]
        done = bool(e["limit"] and (len(stamps) == e["limit"] or text.endswith("␃")))
        if (end["reason"] in ("eos", "limit")) != (done or not e["limit"]):
            raise ValueError("stop")
        pending = bool(e["limit"] and not done and t - e["t_us"] > due(len(stamps)))
        missed = next((j + 1 for j, n in enumerate(late + [pending]) if n), None)
        state = (
            "zero"
            if not e["limit"]
            else ("late" if missed else "pass")
            if done
            else ("censored_miss" if missed else "unknown")
        )
        people[i] = dict(
            state=state,
            count=len(stamps),
            first_late=missed,
            overdue=pending,
            max_late=max(late, default=0),
            ttft=stamps[0][0] if stamps else None,
            observed=lat,
            response=stamps[-1][0] if done else None,
        )
    n = dict(
        observed=len(people),
        eligible=sum(x["state"] != "zero" for x in people.values()),
        ttft=sum(bool(x["count"]) for x in people.values()),
        complete=sum(x["state"] in ("pass", "late") for x in people.values()),
    )
    return dict(n=n, people=people, cutoff=t, physical=physical)
