"""Distinguish a measured drain, a completed group and an eligible comparison."""
from collections import Counter

SD = ("round_robin", "global", "progress", "trim", "efficiency")
AR = "ar_single"
REFERENCES = [(p, AR) for p in SD] + [("trim", "global"), ("efficiency", "trim")]
BUSY = ("D_busy_us", "V_busy_us", "X_busy_us", "Y_busy_us")


def status(rows):
    if any(not r["covered"] for r in rows):
        return "gap"
    return "complete" if all(r["drain_us"] > 0 for r in rows) else "zero"


def compare(condition, ids, totals):
    """The caller verifies the complete input, work, AR mappings and ledgers first."""
    members = {}
    for policy, trial in ids.items():
        values = totals[trial]
        member = dict(**condition, policy=policy, case_id=trial, covered=values["covered"] == "True",
                      drain_us=int(values["drain_us"]), **{k: int(values[k]) for k in BUSY})
        member["status"] = status([member])
        members[policy] = member
    overall = status(members.values())
    for row in members.values():
        # Competition rank across the entire requested set. No partial leaderboard.
        row["rank"] = (1 + sum(other["drain_us"] < row["drain_us"] for other in members.values())
                       if overall == "complete" else None)
    pairs = {}
    for policy, reference in REFERENCES:
        if policy not in members or reference not in members:
            continue
        left, right = members[policy], members[reference]
        state = status([left, right])
        why = [side+"_"+r["status"] for side, r in (("policy", left), ("reference", right))
               if r["status"] != "complete"]
        t, base = left["drain_us"], right["drain_us"]
        pairs[policy, reference] = dict(
            **condition, policy=policy, case_id=ids[policy], reference=reference,
            reference_id=ids[reference], status=state, reason="|".join(why),
            delta_us=t-base if not why else None, speedup=base/t if not why else None)
    return overall, members, pairs


def counts(groups):
    """Each comparison has its own population. Common requires all six trials."""
    for who, ref in REFERENCES:
        offered = [(group, pairs[who, ref], full) for group, pairs, full in groups if (who, ref) in pairs]
        if not offered:
            continue
        scopes = dict(pair=[p for _, p, _ in offered],
                      common=[p for g, p, full in offered if full and g["status"] == "complete"])
        if who == "efficiency":
            scopes["declined"] = [p for g, p, _ in offered if g["declined"]]
        for scope, rows in scopes.items():
            freq = Counter(r["status"] for r in rows)
            deltas = [r["delta_us"] for r in rows if r["status"] == "complete"]
            yield dict(scope=scope, policy=who, reference=ref, total=len(rows), valid=len(deltas),
                       gap=freq["gap"], zero=freq["zero"], faster=sum(d < 0 for d in deltas),
                       tied=deltas.count(0), slower=sum(d > 0 for d in deltas))
