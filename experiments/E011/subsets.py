"""Offline Cartesian product of closed subsets. No production selector or DP."""

from itertools import combinations, product
from fractions import Fraction
from experiments.E006.reference import cost

RULES = ("root_only", "tree_rate", "tree_guard", "deadline_tree")


def enumerate_forest(name, items, budget, start, d, x, y, rate):
    def groups(p, root, left, limit, scores):
        for n in range(min(limit, budget - len(items) + 1, len(scores) + 1)):
            for subset in combinations(scores, n):
                if all(
                    score > 0
                    and path.startswith(root)
                    and len(root) < len(path) < len(root) + left
                    and "␃" not in path[len(root) :]
                    and (path[:-1] == root or path[:-1] in subset)
                    for path in subset
                    for score in [scores[path]]
                ):
                    yield subset

    n = len(items)

    def finish(rows):
        bill = cost(rate, rows)
        return start + d + x + y + bill["duration_us"], bill

    c0 = finish([1] * n)[0]
    g = finish([1])[0] - start
    horizon = c0 + g
    members = [p for p, *_ in items]
    candidates = {}
    for group in product(*(groups(*item) for item in items)):
        k = sum(map(len, group))
        if k + n > budget or name == "root_only" and k:
            continue
        rows = [1 + len(z) for z in group]
        c, fee = finish(rows)
        misses = urgency = 0
        score = 1000 * n
        identity = []
        for (p, root, _, _, scores), subset in zip(items, group):
            next_time = p["s"] + p["F"] + p["c"] * p["P"]
            if p["h"] and c > next_time:
                misses += 1
            for path in subset:
                depth = len(path) - len(root)
                identity.append((p["rank"], depth, path, p["request_id"]))
                score += scores[path]
                if p["h"] and c <= next_time and next_time + depth * p["P"] < horizon:
                    urgency += scores[path]
        identity.sort()
        row = dict(
            k=k,
            ids=[[who, path] for _, _, path, who in identity],
            rows=rows,
            L=n + k,
            physical_rows=fee["P"],
            padding=fee["H"],
            fallback=fee["fallback"],
            penalty_us=fee["penalty_us"],
            V_us=fee["duration_us"],
            C=c,
            T=c - start,
            M=misses,
            W=urgency,
            N=score,
        )
        priority = (
            misses if name in ("tree_guard", "deadline_tree") else 0,
            -urgency if name == "deadline_tree" else 0,
            -Fraction(score, c - start),
            c - start,
            k,
            identity,
        )
        if k not in candidates or priority < candidates[k][0]:
            candidates[k] = priority, row
    best = min(candidates, key=lambda k: candidates[k][0])
    return dict(
        t0=start,
        t_D=start + d,
        C0=c0,
        g=g,
        H0=horizon,
        members=members,
        choices=[candidates[k][1] for k in sorted(candidates)],
        chosen=best,
    )
