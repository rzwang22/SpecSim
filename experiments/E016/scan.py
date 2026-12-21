"""Small standard-library scanner, independent of the event controller."""

from functools import cache
from experiments.E014.reference import original, estimate, subsets, bill


def sweep(prices):
    _, size, y, pool = original()
    grid = estimate(0)

    @cache
    def actions(active):
        order = [i for i, c in active]
        prefix = {i: y[i][:c] for i, c in active}
        rank = {i: j for j, i in enumerate(order)}
        h = [size[i] + c for i, c in active]
        result = []
        for a in subsets("tree_rate", order, prefix, rank, pool):
            if any(len(p) > len(prefix[i]) + 1 for i, p, q in a):
                continue
            k = [1 + sum(j == i for j, _, _ in a) for i in order]
            v = bill(grid, h, k)["ticks"]
            n = len(order) * 1000 + sum(q for i, p, q in a)
            moves = tuple(1 + int(any(j == i and y[i].startswith(p) for j, p, q in a)) for i in order)
            result.append((n, v, (v, len(a), [(i, p) for i, p, q in a]), moves))
        return result

    def drain(flow, d):
        c = [0] * 4
        t = 0
        while active := tuple((flow + s, k) for s, k in zip("ABCD", c) if k < 12)[:2]:
            top = 0
            den = 1
            tie = ()
            for n, v, key, moves in actions(active):
                if n * den > top * (d + v) or n * den == top * (d + v) and key < tie:
                    top, den, tie, delta = n, d + v, key, moves
            t += den
            for (i, _), n in zip(active, delta):
                c["ABCD".index(i[-1])] += n
        return t

    return [[d, *[drain(f"S0{i}", d) for i in range(1, 9)]] for d in prices]
