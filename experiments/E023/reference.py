"""Standard library input reference. Original independent microstep and subset enumeration."""

from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import sys, os
from experiments.E019.reference import Cost, derive, describe, compare
from .integrity import check, same, digest, sha, exact, one


def sources(f):
    check(len(f) == 4 and f.isascii() and all(1 <= int(v) <= 8 for v in f), "digits")
    return {f + chr(65 + j): f"N{int(f[j]):02d}" + chr(65 + j) for j in range(4)}


def derive_case(f, rule, key):
    sched = Cost(f, 0, 0, "R", None)
    sched.source = sources(f)
    x, _, model = derive(("4902", f, "equal", rule), key, switch=sched)
    return describe(x, model, sched, "orig")


def number(c):
    return 0 if c == "␃" else ord(c) - 983040


def explain(model, summary):
    log = model["events"]
    v = [e for e in log if e["event"] == "start" and e["stage"] == "V"]
    d = [e for e in log if e["event"] == "start" and e["stage"] == "D1"]
    by = {e["step"]: [] for e in v}
    for e in log:
        if e["event"] == "commit":
            by[e["step"]].append(list(map(number, e["tokens"])))
    rows = []
    for e in v:
        h = [len(q[-1]) + len(u["prefix"]) for q, u in zip(e["bindings"], e["inputs"])]
        sizes = [a + len(u["paths"]) for a, u in zip(h, e["inputs"])]
        votes = [[number(p[-1]) for p in u["paths"]] for u in e["inputs"]]
        rows.append(
            dict(
                members=e["members"],
                width=max(sizes),
                length=h,
                band=min(3, (max(sizes) - 1) // 8),
                ticks=e["duration_us"],
                key=e["physical_key"],
                chosen=votes,
                commit=by[e["step"]],
            )
        )
    kinds = Counter(x["event"] for x in log)
    return dict(
        t=summary["ticks"],
        d=len(d),
        v=len(v),
        d_fee=sum(x["charged"] for x in d),
        v_fee=sum(e["charged"] for e in v),
        selected=sum(e["rows"] - len(e["members"]) for e in v),
        accepted=kinds["accept"],
        candidates=kinds["pending"],
        shapes=dict(Counter(str(len(e["members"])) + "/" + str(e["execution"]["S"]) for e in v)),
        single=sum(len(e["members"]) == 1 for e in v),
        heads=sum(e["execution"]["mS"] for e in v),
        length=sum(sum(e["execution"]["H"]) for e in v),
        projection=digest(summary),
        rounds=rows,
        events=len(log),
        jobs=len(model["registrations"]),
    )


def verify(raw, row, f, rule, key):
    x, model = derive_case(f, rule, key)
    compare(key, raw, model)
    same(row, explain(model, x), key + " derived")


def inspect_pair(args):
    code, item, out = args
    f, i, l, d = item
    same(f, code, "Cartesian order")
    for rule, row in [("IT", i), ("L", l)]:
        key = f + "-" + rule
        p = out / "raw" / (key + ".gz")
        same(row["raw"], sha(p), key + " archive")
        x, m = derive_case(f, rule, key)
        compare(key, one(p), m)
        r = explain(m, x)
        r.update(path=digest(r.pop("rounds")), raw=sha(p))
        same(row, r, key + " summary")
    dd = l["d"] - i["d"]
    dv = l["v"] - i["v"]
    same(
        d,
        [
            dd,
            dv,
            l["t"] - i["t"],
            "IT" if l["t"] > i["t"] else "L",
            "IT" if dv >= 0 else "L",
            "IT" if 1994 * dd >= -5000 * dv else "L",
        ],
        f + " routes",
    )
    return f if dd == 2 and dv == -1 else None


def population(out):
    items = exact(out / "enumeration.gz", 4096, list)
    labels = ("".join(map(str, nums)) for nums in product(range(1, 9), repeat=4))
    tasks = ((f, row, out) for f, row in zip(labels, items, strict=True))
    with ProcessPoolExecutor(max_workers=int(os.getenv("SPECSIM_WORKERS", "4"))) as pool:
        results = [f for f in pool.map(inspect_pair, tasks, chunksize=8) if f]
    check((out / "omega.txt").read_bytes() == "".join(f + "\n" for f in results).encode(), "omega")
    check(len(list((out / "raw").iterdir())) == 8192, "raw count")
    print("input oracle 8192", len(results), sha(out / "omega.txt"))


if __name__ == "__main__":
    population(Path(sys.argv[1]))
