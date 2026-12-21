"""Explicit authorization for the four legacy examples, independent of the log under review."""

from functools import cache
from copy import deepcopy
from experiments.E014.matrix import trial, templates, T, canonical, digest, pack, rate
from specsim.context_replay import _replay


@cache
def rebuild(n):
    if n not in (0, 1, 4, 7):
        raise ValueError("not a controlled example")
    if n < 2:
        d, f, g, a, p, j = 4902, "S01", "equal", "Y", "tree_rate", 1
        action = (
            [[f + "A", pack([247])], [f + "A", pack([253])]]
            if n
            else [[f + c, pack([253])] for c in "AB"]
        )
    else:
        d, f, j = (4902, "S02", 4) if n == 4 else (2000, "S03", 5)
        g, a, p = "tiered", "X", T
        independent, _ = trial(d, g, "Y", f, p)
        action = next(
            e["analysis"]["winner"]["ids"]
            for e in independent
            if e["event"] == "select" and e["step"] == j
        )
    args = templates(d)[f, g, p]
    l, calls = trial(d, g, a, f, p, force={j: action})
    start = next(e for e in l if e["event"] == "start" and e["step"] == j)
    plan = dict(
        case=args["case_id"],
        step=j,
        members=start["members"],
        roots=[x["prefix"] for x in start["inputs"]],
        stage="tree",
        action=action,
        input_sha=digest(canonical([args, a, rate(0).cells]).encode()),
    )
    return plan, dict(events=l, registrations=calls)


def proof(n):
    return deepcopy(rebuild(n)[0])


def authorize(n, run, permit):
    planned, expected = rebuild(n)
    if canonical(permit) != canonical(planned):
        raise ValueError("frozen plan mismatch")
    replay = _replay(run["events"], planned)
    if canonical(run) != canonical(expected):
        raise ValueError("legacy input mismatch")
    return replay
