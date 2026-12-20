"""Lower bounds for observed but unfinished requests. Never impute a token."""

CUT = dict(
    cut_requests="case_id request_id evidence known_miss_at_cutoff pending_j pending_deadline_us".split(),
    cut_summary="case_id known_miss_at_cutoff unresolved".split(),
)


def cutoff(rows):
    people = []
    for item in rows["slo_requests"]:
        evidence = item["state"]
        pending = due = known = None
        if evidence not in ("complete", "zero"):
            pending = item["count"] + 1
            due = item["arrival_us"] + item["first_budget_us"] + item["count"] * item["period_us"]
            past = bool(item["late_count"])
            now = item["overdue_pending"]
            known = past or now
            evidence = ("unknown", "pending", "delivered", "both")[2 * past + now]
        people.append(
            dict(
                case_id=item["case_id"],
                request_id=item["request_id"],
                evidence=evidence,
                known_miss_at_cutoff=known,
                pending_j=pending,
                pending_deadline_us=due,
            )
        )
    flags = [r["known_miss_at_cutoff"] for r in people]
    return dict(
        cut_requests=people,
        cut_summary=[
            dict(
                case_id=rows["slo"][0]["case_id"],
                known_miss_at_cutoff=flags.count(True),
                unresolved=flags.count(False),
            )
        ],
    )
