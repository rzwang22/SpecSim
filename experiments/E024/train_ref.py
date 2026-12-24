"""Independent action-conditioned estimator. No access to the test cohort."""

from collections import defaultdict, Counter
from fractions import Fraction
from functools import cache
from experiments.E023.order import selected, independent
from experiments.E023.integrity import ROOT, check, same, one
from .strict import historical


@cache
def train():
    historical(ROOT / "cpu")
    totals = Counter()
    seen = set()
    lengths = []
    for episode in independent():
        for b in episode["blocks"]:
            runs = one(ROOT / ("cpu/s%d/%d.gz" % (episode["session"], b["seed"])))["runs"]
            for spec, r in zip(b["order"], runs, strict=True):
                f, arm, m = spec
                key = (episode["session"], f, arm, m)
                check(key not in seen, "repeat")
                seen.add(key)
                same([r["category"], r["arm"], r["body"]["rep"]], spec, "row")
                length = r["window"][5] - r["body"]["origin"]
                same(length, r["elapsed"], "elapsed")
                totals[f, arm] += length
                lengths.append(length)
    check(len(seen) == 8 * 92 * 4 * 2, "training population")
    rows = {}
    by = defaultdict(list)
    u = {}
    v = {}
    weights = {}
    p = {}
    for f, case in sorted(selected().items()):
        a = case["IT"]
        b = case["L"]
        k = "%d,%d,%d,%d" % (a["d"], a["v"], b["d"], b["v"])
        by[k].append(f)
        p[f] = b["t"] - a["t"]
        means = {arm: Fraction(totals[f, arm], 16) for arm in "ILHR"}
        u[f] = means["L"] - means["I"]
        v[f] = (1 if a["t"] >= b["t"] else -1) * (means["H"] - means["R"])
        weights[f] = (u[f] + v[f]) / 2
        rows[f] = dict(group=k, p=p[f], w=[str(w) for w in means.values()], d=str(weights[f]))
    points = set(p.values()) | {0, min(p.values()) - 1}

    def scan(values):
        # Drop one entire price class at each boundary.
        obj = sum(values.values())
        count = len(values)
        scores = {}
        for k in sorted(points):
            for f, price in p.items():
                if price == k:
                    obj -= values[f]
                    count -= 1
            scores[k] = (count, obj)
        top = max(sc for n, sc in scores.values())
        return [[k, n, str(q)] for k, (n, q) in scores.items()], [
            k for k, (n, q) in scores.items() if q == top
        ]

    grid, winners = scan(weights)
    roles = {a: {} for a in "ILHCT"}
    groups = {}
    for k, fs in sorted(by.items()):
        group = sum(weights[f] for f in fs)
        mode = ["L", "IT"][group > 0]
        for f in fs:
            votes = [True, False, p[f] > 0, group > 0, p[f] > winners[-1]]
            for arm, choice in zip(roles, votes):
                roles[arm][f] = ("L", "IT")[choice]
        groups[k] = dict(
            C=mode,
            n=len(fs),
            d=str(group),
            H=sum(p[f] > 0 for f in fs),
            T=sum(p[f] > winners[-1] for f in fs),
        )
    return dict(
        rows=rows,
        best=winners,
        theta=winners[-1],
        grid=grid,
        range=[min(lengths), max(lengths)],
        groups=groups,
        ablations=[scan(u)[1][-1], scan(v)[1][-1]],
        tables=roles,
        gain={
            a: str(sum(weights[f] * (choice == "IT") for f, choice in arm.items()))
            for a, arm in roles.items()
        },
    )


def validate(other):
    same(other, train(), "reference calibration")
