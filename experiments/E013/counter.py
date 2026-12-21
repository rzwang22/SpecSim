"""Intervene before a decision and locate the earliest permissible observable change."""

from copy import deepcopy
from experiments.E012.codec import canonical, pack
from specsim.online import simulate
from specsim.forest_plan import normalize, plans
from .online import design


def counter(what):
    t, a = next(
        (t, a)
        for t, a in plans(normalize(canonical(design(2, 5, flows=["S02"]))))
        if t["policy"] == "deadline_tree" and t["rule"] == "deadline"
    )
    b = deepcopy(a)
    new = b["requests"]
    if what == "hidden":
        new[0]["private_target"] = pack([0])
        barrier = "target_read"
    if what == "arrival":
        new[-1]["arrival_us"] += 7
        barrier = "arrival"
    if what == "future":
        # A future root can be modified only in the inaccessible replay table.
        p = new[0]["private_target"][:2]
        new[0]["drafts"][p] = []
        new[0]["scores"][p] = []
        barrier = "draft_read"
    left, right = simulate(**a), simulate(**b)
    u, v = next((x, y) for x, y in zip(left, right) if x != y)
    return (
        u["event"] == barrier
        and (what != "arrival" or u["t_us"] == 11)
        and (what != "future" or u["step"] == 2)
    )
