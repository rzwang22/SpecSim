"""Project explicit ID-bound secondary terms from production observations."""

from experiments.E017.matrix import measure


def observe(events):
    result = measure(events)
    terms = events[0]["terms"]["secondary"]
    for i, p in result["people"].items():
        due = terms[i]["first_budget_us"] + p["arrival"]
        period = terms[i]["period_us"]
        late = []
        for actual in p["delivery"]:
            late.append(max(actual - due, 0))
            due += period
        first = next((j for j, d in enumerate(late, 1) if d), None)
        v = p["tiered"] = dict(late=late, max_late=max(late, default=0), first_late=first)
        if p["response"] is None:
            zero = p["state"] == "zero"
            overdue = not zero and due < result["cutoff"]
            if not first and overdue:
                v["first_late"] = len(late) + 1
            v.update(
                state="zero" if zero else "censored_miss" if first or overdue else "unknown",
                overdue=overdue,
            )
    return result["people"]
