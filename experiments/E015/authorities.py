"""Issue manifests from original integer inputs and independently derived actions. No event files."""

from pathlib import Path
from itertools import product
from fractions import Fraction
from experiments.E014.reference import original, estimate, canon, band
from .reference import material, digest
from .independent import F, D, TR, HO, arcs, forward, points, lower
import gzip, sys, json


def build(case, f, d, t, dom, path=None, w=0):
    items, terms = material(f, "equal")
    sha = digest(
        dict(
            case=case,
            requests=items,
            deadlines=terms,
            tau=t,
            d=d,
            rule=dict(kind="A" if path else "mask", mask=w),
            curve=dict(cells=estimate(0)),
        )
    )
    order = [0, 1]
    progress = [0] * 4
    actions = []
    y = original()[2]
    for j in range(1, 49):
        members = [items[z]["id"] for z in order]
        roots = [y[i][: progress[z]] for i, z in zip(members, order)]
        a = dict(step=j, members=members, roots=roots)
        if path:
            m, ids = path[j - 1]
            actions.append(dict(a, stage="mode", action=m))
            if m == "S" and dom == "J":
                actions.append(dict(a, stage="tree", action=ids))
        else:
            b = band(max(len(r) + original()[1][i] for r, i in zip(roots, members))) + 4 * (
                len(order) - 1
            )
            if w >> b & 1:
                actions.append(dict(a, stage="mode", action="A"))
                break
            ids = []
        for i, z in zip(members, order):
            progress[z] += 1 + sum(who == i and y[i].startswith(p) for who, p in ids)
        vacant = [i for i in range(4) if not progress[i]]
        next_order = []
        for z in order:
            if progress[z] < 12:
                next_order.append(z)
            elif vacant:
                next_order.append(vacant.pop(0))
        order = next_order
        if not order:
            break
    return dict(input_sha=sha, actions=actions, case=case)


def closed(f, d, w):
    x = (0, 0, 0, 0)
    value = 0
    while sum(x) < 48:
        h = [original()[1][f + c] + k for c, k in zip("ABCD", x) if k < 12][:2]
        b = band(max(h)) + 4 * (len(h) - 1)
        opts = arcs(f, x)
        if w >> b & 1:
            v, _, _, _, x = min(opts, key=lambda e: (Fraction(-e[1], d + e[0]), e[0], len(e[3]), e[2]))
            value += v + d
        else:
            v, _, _, _, x = opts[0]
            value += v
    return value


def issue(out):
    plans = {}
    for dom, f, d in product(("R", "J"), F, D):
        for t in points(dom, f, d):
            case = f"offline/{dom}-{f}-{d}-{t}"
            plans[case] = build(
                case, f, d, t if type(t) == int else 0, dom, lower(forward(dom, f, d), t)[1]
            )
    w = min(range(256), key=lambda i: (sum(closed(f, 3000, i) for f in TR), i.bit_count(), i))
    for flows, sign in ((TR, -1), (HO, 1)):
        f = next((f for f in flows if (closed(f, 3000, w) - closed(f, 3000, 0)) * sign > 0), None)
        if f:
            plans["flip/" + f] = build("flip/" + f, f, 3000, 0, None, w=w)
    with (
        (out / "authorities.gz").open("xb") as g,
        gzip.GzipFile(filename="", mode="wb", fileobj=g, mtime=0) as stream,
    ):
        stream.write(canon(plans))


if __name__ == "__main__":
    issue(Path(sys.argv[1]))
