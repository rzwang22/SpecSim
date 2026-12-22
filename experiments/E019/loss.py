"""Exact counterfactual objectives over independently reset streams."""

from fractions import Fraction
from collections import Counter
from experiments.E018.matrix import compare, vector, divergence

ORDER = ("A", "L", "IT")


def domain(pred, weights):
    items = list(weights.items()) if isinstance(weights, dict) else list(weights)
    w = dict(items)
    if (
        len(items) != len(w)
        or set(w) - pred.keys()
        or any(type(n) != int or n < 0 for n in w.values())
        or not sum(w.values())
    ):
        raise ValueError("weight domain")
    return w


def objective(pred, actual, weights):
    w = domain(pred, weights)
    if set(pred) != set(actual):
        raise ValueError("missing observation")
    arms = [r for r in ORDER if r in next(iter(pred.values()))]
    if not arms or any(set(row) != set(arms) for table in (pred, actual) for row in table.values()):
        raise ValueError("incomplete panel")

    def ties(v):
        return [a for a in arms if v[a] == min(v.values())]

    def total(data):
        return {a: sum(n * data[f][a] for f, n in w.items()) for a in arms}

    p, r = total(pred), total(actual)
    a = ties(p)[0]
    best = min(r.values())
    perfect = sum(n * min(actual[f].values()) for f, n in w.items())
    selected = sum(n * actual[f][ties(pred[f])[0]] for f, n in w.items())

    def cost(z, base):
        return [z, str(Fraction(z, sum(w.values()))), str(Fraction(z, base)) if base else None]

    return dict(
        choice=a,
        ties=ties(p),
        optimal=ties(r),
        P=p,
        R=r,
        uniform=cost(r[a] - best, best),
        individual=cost(selected - perfect, perfect),
        space=cost(best - perfect, perfect),
        total=cost(r[a] - perfect, perfect),
        by_flow={
            f: [
                ties(pred[f]),
                ties(actual[f]),
                n * (actual[f][ties(pred[f])[0]] - min(actual[f].values())),
            ]
            for f, n in sorted(w.items())
            if n
        },
    )


def aggregate(cases, weights):
    weights = domain(cases, weights)
    for f, count in weights.items():
        if count and (
            not cases[f]["people"]
            or any(
                p.get("state") not in ("pass", "late") or p.get("response") is None
                for p in cases[f]["people"].values()
            )
        ):
            raise ValueError("incomplete case")
    n = sum(weights.values())
    out = [sum(weights[f] * vector(cases[f])[j] for f in weights if weights[f]) for j in range(5)]
    people = [(p, weights[f]) for f in weights for p in cases[f]["people"].values() if weights[f]]
    count = sum(x for _, x in people)

    def tail(k):
        rank = (count * 95 + 99) // 100
        for y, m in sorted((p[k], x) for p, x in people):
            rank -= m
            if rank <= 0:
                return y

    return dict(
        sums=out,
        means=[str(Fraction(x, n if j == 0 else count)) for j, x in enumerate(out)],
        p95=[tail(k) for k in ("ttft", "response")],
    )


def pair(x, y, left, right):
    diff, who = compare(x, y)
    # Pair by physical key and cancel shared occurrences before attributing a gap.
    d = Counter()
    for sign, jobs in ((1, left), (-1, right)):
        for _, s, k, _, n in jobs:
            d[s, k] += n * sign
    return dict(
        delta=diff,
        people=who,
        first=divergence(x, y),
        cost=[[s, k, n] for (s, k), n in sorted(d.items()) if n],
        harm=[
            [
                sorted(i for i, u in who.items() if u[j] < 0),
                sorted(i for i, u in who.items() if u[j] > 0),
            ]
            for j in (4, 5)
        ],
    )


def panel(book, flows, arms, blocks, t):
    w = dict.fromkeys(flows, 1)
    total = []
    pairs = []
    loss = []

    def view(b):
        return {a: {f: book.cases[book.label(f, a, b, t)] for f in flows} for a in arms}

    for b in blocks:
        data = view(b)
        for a, rows in data.items():
            total.append([b, t, a, aggregate(rows, w)])
        for x, y in (("IT", "L"), ("A", "L"), ("A", "IT")):
            if x in data and y in data:
                for f in flows:
                    pairs.append(
                        [
                            b,
                            t,
                            f,
                            x,
                            y,
                            pair(
                                data[x][f],
                                data[y][f],
                                book.jobs[book.label(f, x, b, t)],
                                book.jobs[book.label(f, y, b, t)],
                            ),
                        ]
                    )
        for ar in [arms] if len(arms) == 2 else [arms[1:], arms]:
            for j in range(3):

                def scores(h):
                    v = view(h)
                    return {f: {a: vector(v[a][f])[j] for a in ar} for f in flows}

                loss.append([b, t, len(ar), j, objective(scores(0), scores(b), w)])
    return [total, pairs, loss]
