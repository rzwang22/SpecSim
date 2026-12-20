"""Recompute cutoff evidence from the reference trajectory and the public input terms."""


def derive_cut(rows):
    (summary,) = rows["summary"]
    terms = {q["request_id"]: q for q in rows["slo_requests"]}
    people = []
    counts = dict(case_id=summary["case_id"], known_miss_at_cutoff=0, unresolved=0)
    for user in rows["requests"]:
        rid = user["request_id"]
        p = terms[rid]
        j = next_due = fail = None
        why = "complete" if user["limit"] else "zero"
        if user["limit"] and not user["completed"]:
            j = 1
            next_due = user["arrival_us"] + p["first_budget_us"]
            why = "unknown"
            for token in rows["tokens"]:
                if token["request_id"] == rid:
                    if token["t_us"] > next_due:
                        why = "delivered"
                    j += 1
                    next_due += p["period_us"]
            if next_due < summary["drain_us"]:
                why = "both" if why == "delivered" else "pending"
            fail = why != "unknown"
            counts["known_miss_at_cutoff" if fail else "unresolved"] += 1
        people.append(
            dict(
                case_id=summary["case_id"],
                request_id=rid,
                evidence=why,
                known_miss_at_cutoff=fail,
                pending_j=j,
                pending_deadline_us=next_due,
            )
        )
    return dict(cut_requests=people, cut_summary=[counts])
