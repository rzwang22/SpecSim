"""Compare frozen workload integrals to real reruns; never modify an execution."""

import sys
from collections import Counter, defaultdict
from statistics import mean, median
from fractions import Fraction
from pathlib import Path
from experiments.E013.work import read, save
from .bench import work, prices, DATA
from .matrix import P, trial, key, label, vector, sub, factor
from .legacy import check, same


def rank(vals):
    if len(vals) != 3 or None in vals:
        return "uncovered"
    if all(x < 0 for x in vals):
        return "IT"
    if all(x > 0 for x in vals):
        return "L"
    return "uncertain" if any(vals) else "tie"


def condition(f, r, b, m):
    return key(f, r, P["main"], P["main"], 0, mode="P" if m == "P" else f"{b}_{m}")


def extra(pr):
    for b, z in pr.items():
        for m in "DVR":
            for f in P["flows"]:
                for r in ("L", "IT"):
                    yield condition(f, r, b, m), z["ticks"]


def fixed(jobs, row, p, enabled):
    # Reconstruct from the original release-to-commit mapping, with FIFO checks.
    delivery = {i: [] for i in row["people"]}
    seq = sorted(delivery, key=lambda i: (row["people"][i]["arrival"], i))
    slots = [None, None]
    done = idle = 0
    admitted = {}
    prev = 0
    schedule = []
    for j in jobs:
        n = j["step"]
        if n != prev:
            if not any(slots) and seq:
                gap = max(0, row["people"][seq[0]]["arrival"] - done)
                idle += gap
                done += gap
            for pos, i in enumerate(slots):
                if i is None and seq and row["people"][seq[0]]["arrival"] <= done:
                    slots[pos] = seq.pop(0)
                    admitted[slots[pos]] = done
            same(slots, row["path"][n - 1][0], "infeasible fixed membership")
        prev = n
        a = j["stage"]
        charge = p[j["key"]] if a in enabled else j["pred"]
        schedule.append([n, a, j["key"], done, done + charge])
        done += charge
        if a == "V":
            for pos, i in enumerate(slots):
                if i:
                    toks = row["people"][i]["delivery"]
                    off = len(delivery[i])
                    delivery[i].extend([done] * toks.count(toks[off]))
                    if len(delivery[i]) == len(toks):
                        slots[pos] = None
    return dict(schedule=schedule, delivery=delivery, admit=admitted, idle=idle, model=done - idle)


def signed(left, right, lookup):
    a, b = [Counter(x["key"] for x in arm) for arm in (left, right)]
    diff = []
    for k in sorted(a.keys() | b.keys()):
        n = a[k] - b[k]
        if n:
            s, p = lookup[k]
            diff.append([k, n, s, p])
    return sum((a & b).values()), diff


def profile(w, pr, cases):
    groups = defaultdict(list)
    lookup = {}
    for j in w["jobs"]:
        groups[j["case"]].append(j)
        item = (j["stage"], j["pred"])
        check(lookup.setdefault(j["key"], item) == item, "cost per key")
    for b, z in pr.items():
        costs = z["ticks"]
        wape = {}
        for s in ("D1", "V"):
            ks = [x["key"] for x in w["jobs"] if x["stage"] == s]
            wape[s] = [
                str(
                    Fraction(
                        sum(abs(lookup[k][1] * z["den"] - z["median"][k] * 5000) for k in sample),
                        sum(z["median"][k] * 5000 for k in sample),
                    )
                )
                for sample in (ks, set(ks))
            ]
        out = {}
        for f in P["flows"]:

            def get(m, r):
                return cases[label(condition(f, r, b, m))]

            arms = []
            ledger = {}
            effects = {}
            for r in ("IT", "L"):
                rows = groups[label(condition(f, r, b, "P"))]
                arms.append(rows)
                for mode, enabled in zip("PDVR", [[], ["D1"], ["V"], ["D1", "V"]]):
                    ref = fixed(rows, get("P", r), costs, enabled)
                    live = get(mode, r)
                    same(
                        [live["path"], live["idle"], live["ticks"]],
                        [get("P", r)["path"], ref["idle"], ref["model"] + ref["idle"]],
                        (b, f, r, mode),
                    )
                    for i, u in live["people"].items():
                        same([u["delivery"], u["admit"]], [ref["delivery"][i], ref["admit"][i]], i)
                    ledger[r + "/" + mode] = ref
                effects[r] = factor([vector(get(m, r)) for m in "PDVR"])
            ys = [sub(vector(get(m, "IT")), vector(get(m, "L"))) for m in "PDVR"]
            effects["pair"] = factor(ys)
            shared, diff = signed(*arms, lookup)
            residual = [[k, n, s, p, costs[k], n * (costs[k] - p)] for k, n, s, p in diff]
            error = ys[-1][0] - ys[0][0]
            same(sum(a[-1] for a in residual), error, (b, f))
            loss = max(0, ys[-1][0] if ys[0][0] < 0 else -ys[-1][0])
            out[f] = dict(
                values=ys,
                effects=effects,
                shared=shared,
                residual=residual,
                error=error,
                absolute=abs(error),
                regret=loss,
                fixed=ledger,
            )
        yield [b, wape, out]


def report(data, profiles):
    print(data["env"])
    for field in ("forward", "read", "total", "build", "select"):
        vals = [x["ns"][field] for x in data["records"] if field in x["ns"]]
        print(field, len(vals), median(vals), max(vals))
    for (b, z), (seed, wape, out) in zip(prices(data).items(), profiles, strict=True):
        print(
            "block",
            b,
            "den",
            z["den"],
            "noise",
            z["abs_median"],
            z["peak"],
            "WAPE work,key",
            [[s, *[round(float(Fraction(a)), 6) for a in v]] for s, v in wape.items()],
        )
        loss = [(v["regret"], f) for f, v in out.items()]
        print(
            "loss",
            max(loss),
            mean(n for n, _ in loss),
            "pair MAE",
            mean(v["absolute"] for v in out.values()),
        )
        for group in [*P["groups"], P["flows"]]:
            for m, mode in enumerate("PDVR"):
                print(
                    "group",
                    group[0],
                    len(group),
                    mode,
                    *map(sum, zip(*(out[f]["values"][m] for f in group))),
                )
        for f, v in out.items():
            print(
                "pair",
                f,
                [x[0] for x in v["values"]],
                "error",
                v["error"],
                "loss",
                v["regret"],
                "shared",
                v["shared"],
                "only",
                [sum(abs(x[1]) for x in v["residual"] if x[2] == s) for s in ("D1", "V")],
                "D,V,I",
                [x[0] for x in v["effects"]["pair"]],
            )
    for f in P["flows"] + ["all"]:
        ds = [
            sum(v["values"][3][0] for k, v in out.items() if k == f or f == "all")
            for _, _, out in profiles
        ]
        print("rank", f, ds, rank(ds))


if __name__ == "__main__":
    data = read(Path(sys.argv[1]))[0]
    pr = prices(data)
    cases = dict(read(Path(sys.argv[2]) / "cases.gz"))
    for k, p in extra(pr):
        cases[label(k)] = trial(k, p)[1]
    report(data, list(profile(work(), pr, cases)))
