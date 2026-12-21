"""Independent shallow comparison, global subset mask and exact rational ordering."""

from fractions import Fraction
from experiments.E016.reference import estimate, subsets, bill


def options(states, d):
    rank = {i: j for j, i in enumerate(sorted(states))}
    roots = {i: states[i][0] for i in rank}
    h = [states[i][1] for i in rank]
    pool = {(i, p): states[i][2] for i, p in roots.items()}
    choices = []
    for edges in subsets("tree_rate", list(rank), roots, rank, pool):
        counts = [1 + sum(i == j for j, _, _ in edges) for i in rank]
        v = bill(estimate(0), h, counts)
        n = 1000 * len(rank) + sum(s for _, _, s in edges)
        t = d + v["ticks"]
        ids = [[i, p] for i, p, _ in edges]
        choice = dict(ids=ids, N=n, T=t, V=v["ticks"], S=v["S"], source=v["source"], r=counts)
        choices.append(((-Fraction(n, t), t, len(ids), ids), choice))
    return [x for _, x in sorted(choices)]
