"""Held-out errors, per-pair direction, and support for emitted tensors."""

from collections import defaultdict, Counter
from itertools import combinations
from statistics import median
from fractions import Fraction
from experiments.E013.work import DATA, read, canonical
from .fit import BLOCKS, HOLD, train


def samples(folder=DATA / "timing"):
    keys = {k: v["shape"] for k, v in read(folder / "keys.gz") if not k.startswith("probe/")}
    raw = {k: defaultdict(list) for k in keys}
    for block in BLOCKS:
        for k, t, *_ in read(folder / f"{block}.gz"):
            if k in keys:
                raw[k][str(block)].append(t)
                raw[k]["pooled"].append(t)
    return keys, {k: {b: median(t) for b, t in v.items()} for k, v in raw.items()}


def group(m, s):
    return m, sum(s > x for x in (8, 16, 24))


def assess(folder=DATA / "timing"):
    keys, values = samples(folder)
    params = defaultdict(list)
    curve, proof = train(folder=folder)
    known = set()
    exact = set()
    bins = set()
    hold = []
    for k, r in keys.items():
        if k.startswith("hold/V/"):
            hold.append(k)
        if k.startswith("train/V/"):
            known.add(canonical(r))
            exact.add((r["m"], r["S"]))
            bins.add(group(r["m"], r["S"]))
        if k.startswith("train/"):
            st = k.split("/")[1]
            t = values[k]["pooled"]
            params[st].append(t)
            if st == "V":
                params[r["L"]].append(t)

    def estimate(k):
        r = keys[k]
        if "/D/" in k:
            return [median(params["D"])] * 3
        cell = proof["cells"][(r["m"] - 1) * 4 + group(r["m"], r["S"])[1]]
        return [
            median(params["V"]),
            median(params.get(r["L"], params["V"])),
            float(Fraction(cell["ns"])),
        ]

    tables = defaultdict(list)
    rounding = []
    counts = [len(hold), 0, 0, 0]
    for k in hold:
        r = keys[k]
        m, s = r["m"], r["S"]
        flags = [canonical(r) in known, (m, s) in exact, group(m, s) in bins]
        for i, x in enumerate(flags, 1):
            counts[i] += x
        tables["all"].append(k)
        for name, ok in zip(("fine", "exact", "bin"), flags):
            tables[name + ("_seen" if ok else "_new")].append(k)
        if not flags[1]:
            tables["unknown"].append(k)
        x = Fraction(estimate(k)[2]) * 5000 / Fraction(proof["denominator"])
        rounding.append(
            abs(float(x) - curve.bill(tuple(r["H"]), tuple(1 + len(x) for x in r["depths"])).ticks)
        )

    def errors(domain):
        y = [values[k]["pooled"] for k in domain]
        out = {}
        for i, name in enumerate(["M0", "M1", "M2"]):
            e = [abs(estimate(k)[i] - t) for k, t in zip(domain, y)]
            out[name] = dict(
                n=len(domain),
                mae=sum(e) / len(e),
                wape=sum(e) / sum(y),
                max_ns=max(e),
                worst=domain[e.index(max(e))],
            )
        return out

    totals = defaultdict(Counter)
    for cid, step, stage, k in read(folder / "links.gz"):
        if cid[:3] not in HOLD or "-ar_single#" in cid:
            continue
        a = totals[cid[:3], cid.split("-")[2]]
        a.update(values[k])
        a.update(dict(zip(["M0", "M1", "M2"], estimate(k))))
    pairs = {}

    def sign(x):
        return (x > 0) - (x < 0)

    for flow in HOLD:
        for u, v in combinations(("root_only", "efficiency", "tree_guard", "deadline_tree"), 2):
            delta = {k: t - totals[flow, v][k] for k, t in totals[flow, u].items()}
            y = delta.pop("pooled")
            blocks = [sign(delta[str(s)]) for s in BLOCKS]
            result = {
                n: ("same" if sign(delta[n]) == sign(y) else "tie" if not delta[n] else "reverse")
                for n in ("M0", "M1", "M2")
            }
            pairs["/".join((flow, u, v))] = dict(
                delta, observed=y, unstable=len(set(blocks)) > 1, order=result
            )
    return dict(
        coverage=counts,
        pairs=pairs,
        rounding_max_ticks=max(rounding),
        rounding_mae_ticks=sum(rounding) / len(rounding),
        **{k: errors(v) for k, v in tables.items()},
    )


def support(shapes):
    rows = [
        r["shape"]
        for k, r in read(DATA / "timing/keys.gz")
        if "/V/" in k and not k.startswith("probe/")
    ]
    fine = {canonical(r) for r in rows}
    exact = {(r["m"], r["S"]) for r in rows}
    out = {}
    for tag, calls in shapes.items():
        u = {canonical(s) for s, f in calls}
        out[tag] = dict(
            calls=len(calls),
            unique=len(u),
            fine=sum(canonical(s) in fine for s, f in calls),
            unique_fine=len(u & fine),
            coarse=sum((s["m"], s["S"]) in exact for s, f in calls),
            novel=sorted({(s["m"], s["S"]) for s, f in calls} - exact),
            fallback=sum(f for s, f in calls),
            fallback_keys=sorted({(s["m"], s["S"]) for s, f in calls if f}),
        )
    return out
