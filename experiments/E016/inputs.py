"""Offline domain validation and lossless split. No future capability in policy inputs."""

from functools import cache
from experiments.E015.inputs import inputs, TIER, FLOWS as FLOWS
from specsim.staged import Layers


@cache
def dataset():
    first, second = {}, {}
    groups = {}
    for f, rows in inputs().items():
        groups[f] = []
        for r in rows:
            groups[f].append({k: v for k, v in r.items() if k not in ("scores", "drafts")})
            i = r["id"]
            for root, weights in r["scores"].items():
                first[i, root] = []
                for path, q in weights:
                    if len(path) == len(root) + 1:
                        first[i, root].append((path[-1], q))
                    else:
                        second.setdefault((i, root, path[:-1]), []).append((path[-1], q))
                eligible = {root + t for t, q in first[i, root] if t != "␃" and len(root) < 11}
                if bool(eligible) != (len(root) < 11) or any(
                    len(second[i, root, p]) != 1 for p in eligible
                ):
                    raise ValueError("fixed-price ablation precondition")
    return groups, Layers(first, second)


def arguments(case, f, term, rule, curve, fees):
    groups, source = dataset()
    r = groups[f]
    timing = TIER if term == "tiered" else [(14000, 6000)] * 4
    deadlines = {
        x["id"]: dict(first_budget_us=a, period_us=b) for x, (a, b) in zip(r, timing, strict=True)
    }
    return dict(
        case=case, requests=r, source=source, curve=curve, fees=fees, rule=rule, deadlines=deadlines
    )
