"""Exact, input-only shallow state enumeration. No simulator or production imports."""

from fractions import Fraction
from functools import cache
from itertools import combinations
from experiments.E016.reference import FLOWS, ARR, Y, SIZE, POOL, estimate, subsets, bill, check
from .legacy import ids

GRID = estimate(0)
TERMS = {
    "equal": [(14000, 6000)] * 4,
    "tiered": [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)],
}


@cache
def choices(state):
    active = [i for i, n in state]
    rank = {i: j for j, i in enumerate(active)}
    roots = {i: Y[i][:n] for i, n in state}
    h = [SIZE[i] + n for i, n in state]
    pool = {(i, p): {k: q for k, q in POOL[i, p].items() if k[:-1] == p} for i, p in roots.items()}
    opts = []
    for edges in subsets("tree_rate", active, roots, rank, pool):
        rows = [1 + sum(j == i for j, p, q in edges) for i in active]
        v = bill(GRID, h, rows)["ticks"]
        selected = tuple((i, p) for i, p, q in edges)
        opts.append((1000 * len(rows) + sum(q for i, p, q in edges), v, selected))
    return tuple(opts)


def better(x, y, d):
    m = x[0] * (d + y[1]) - y[0] * (d + x[1])
    return m > 0 or m == 0 and (x[1], len(x[2]), x[2]) < (y[1], len(y[2]), y[2])


def first(opts, d):
    w = opts[0]
    for x in opts[1:]:
        if better(x, w, d):
            w = x
    return w


@cache
def envelope(state):
    opts = choices(state)
    cuts = {700, 2601}
    for a, b in combinations(opts, 2):
        if a[0] != b[0]:
            k = (b[0] * a[1] - a[0] * b[1]) // (a[0] - b[0])
            cuts.update(t for t in (k, k + 1) if 700 < t <= 2600)
    out = []
    for d, u in zip(sorted(cuts), sorted(cuts)[1:]):
        w = first(opts, d)
        check(w == first(opts, u - 1), "missed intersection")
        if out and w == out[-1][-1]:
            out[-1][1] = u - 1
        else:
            out.append([d, u - 1, w])
    return out


def affine(c, d, t=0):
    return c[0] + c[1] * d + c[2] * t


def trace(f, r, d):
    slots = [f + "A", f + "B"]
    queue = [f + "C", f + "D"]
    history = {f + i: [] for i in "ABCD"}
    path = []
    end = [0, 0, 0]
    prev = None
    while any(slots):
        state = tuple(sorted((i, len(history[i])) for i in slots if i))
        ar = r == "IT" and (not path or all(n == 11 for i, n in state))
        if ar:
            w = choices(state)[0]
        else:
            w = next(w for lo, hi, w in envelope(state) if lo <= d <= hi)
        n, v, paths = w
        end = [end[0] + v, end[1] + int(not ar), end[2] + int(prev is not None and prev != ar)]
        path.append((tuple(slots), state, ar, w, tuple(end)))
        prev = ar
        for j, i in enumerate(slots):
            if i:
                take = 1 + int((i, Y[i][: len(history[i]) + 1]) in paths)
                history[i].extend([end] * take)
                if len(history[i]) == 12:
                    check(affine(end, d) > max(ARR), "premature slot")
                    slots[j] = queue.pop(0) if queue else None
    totals = [end]
    for k in (0, -1):
        totals.append(
            [sum(h[k][p] for h in history.values()) - (sum(ARR) if not p else 0) for p in range(3)]
        )
    return tuple(path), totals, history


def serialize(path):
    return [
        [slots, state, "A" if ar else "L", n, v, [[i, ids(p[-1:])[0]] for i, p in selected], clock]
        for slots, state, ar, (n, v, selected), clock in path
    ]


def crossing(a, b):
    return str(Fraction(b[0] * a[1] - a[0] * b[1], a[0] - b[0]))


def deadlines(history):
    out = {}
    for term, g in TERMS.items():
        for (i, times), arrival, (first, period) in zip(history.items(), ARR, g, strict=True):
            # Each (slack,cost coefficient,switch count) gives the whole half-plane.
            planes = [[arrival + first + period * j - v, n, w] for j, (v, n, w) in enumerate(times)]

            def bound(k):
                limits = []
                for slack, n, w in planes:
                    free = slack if k == 1 else slack - 1994 * n
                    rate = n if k == 1 else w
                    if rate:
                        limits.append(free // rate)
                    elif free < 0:
                        return "never"
                return min(limits) if limits else "always"

            out[i + "/" + term] = dict(planes=planes, d_last=bound(1), tau_last=bound(2))
    return out


def scan():
    matrix = []
    segments = []
    previous = {}
    for d in range(700, 2601):
        delta = [[0, 0, 0] for _ in range(3)]
        runs = {}
        changed = []
        for f in FLOWS:
            for r in ("L", "IT"):
                name = f + "-" + r
                path, coef, h = trace(f, r, d)
                runs[name] = (path, coef, h)
                if d > 700 and previous[name] != path:
                    j = next(j for j, (a, b) in enumerate(zip(previous[name], path)) if a != b)
                    x, y = previous[name][j], path[j]
                    check(x[:3] == y[:3], "first differing state")
                    changed.append([name, j + 1, crossing(x[3], y[3])])
                previous[name] = path
                for row, u in zip(delta, coef):
                    for j, z in enumerate(u):
                        row[j] += z if r == "IT" else -z
        if changed or not segments:
            proof = {
                k: dict(path=serialize(path), coeff=coef, deadlines=deadlines(h))
                for k, (path, coef, h) in runs.items()
            }
            segments.append(dict(lo=d, hi=d, delta=delta, changes=changed, proof=proof))
        segments[-1]["hi"] = d
        check(delta == segments[-1]["delta"], "non-affine")
        matrix.append([d, *[affine(c, d) for c in delta]])
    return dict(scan=matrix, segments=segments)


def report():
    x = scan()
    for s in x["segments"]:
        print(s["lo"], s["hi"], s["delta"], s["changes"])
    for j in (1, 2, 3):
        print("first", j, next((z[0] for z in x["scan"] if z[j] < 0), None))
    for d in [718, 719, 2116, 2117]:
        for r in ("L", "IT"):
            p, c, h = trace("S02" if d < 1000 else "S03", r, d)
            print(r, d, len(p), affine(c[0], d), serialize(p)[8 if d < 1000 else 11 + (r == "IT")])


if __name__ == "__main__":
    report()
