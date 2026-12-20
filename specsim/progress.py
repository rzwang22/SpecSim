"""A two-phase policy plugin and its record-only order check."""
from .selection import Frontier
from .order_replay import check_progress


def progress(view):
    pool = Frontier(view)
    for offer in sorted(view.offers, key=lambda o: (-o.goal, o.arrival)):
        remaining = offer.goal
        for _ in range(offer.phase_cap):
            if remaining <= 0 or not (item := pool.take((offer,), 1)):
                break
            remaining -= item.score
    return pool.fill()
