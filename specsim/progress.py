"""A two-phase policy plugin and its record-only order check."""
from .selection import Frontier, check_order, ranked


def progress(view):
    pool = Frontier(view)
    for offer in sorted(view.offers, key=lambda o: (-o.goal, o.arrival)):
        remaining = offer.goal
        for _ in range(offer.phase_cap):
            if remaining <= 0 or not (item := pool.take((offer,), 1)):
                break
            remaining -= item.score
    return pool.fill()


def check_progress(records, nodes, budget, picks):
    groups = ranked(records, nodes)
    room = budget - len(records)
    scheduled, rest = [], []
    # Stable sorting retains the original arrival order for tied goals.
    for row in sorted(records, key=lambda r: -r["goal"]):
        local = groups[row["request_id"]]
        count, score = 0, 0
        for entry in local[:min(row["phase_cap"], room)]:
            if score >= row["goal"]:
                break
            score -= entry[0]  # rank key is negative path score
            count += 1
        scheduled.extend((entry, 1) for entry in local[:count])
        room -= count
        rest.extend(local[count:])
    scheduled.extend((entry, 2) for entry in sorted(rest)[:room])
    check_order(picks, scheduled)
