"""E014 execution always starts in the production online controller."""

import json, sys, gzip
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
from itertools import product
from pathlib import Path
from experiments.E013.work import CODES, canonical, save, dump
from experiments.E013.online import design, profile
from experiments.E012.codec import pack, unpack
from specsim.forest_plan import plans, normalize
from specsim.context import Contract, fixed
from specsim.online import simulate
from .fit import train
from .support import samples, support, assess
from .frozen import scan

PLAN = json.loads(Path(__file__).with_name("plan.json").read_bytes())
T = "deadline_tree"
AR = "ar_single"


def cases():
    for p in product(PLAN["D"], PLAN["terms"], PLAN["arms"], PLAN["flows"], PLAN["policies"]):
        yield (*p, 0)
    for k, g, f, a in product(PLAN["blocks"], PLAN["terms"], PLAN["hold"], PLAN["sensitivity"]):
        yield 4902, g, ("Y" if a == "AR" else a), f, (AR if a == "AR" else T), k


def label(p):
    d, g, a, f, s, b = p
    return "/".join(map(str, (b, d, g, a, f, s)))


@cache
def templates(d):
    doc = design(d, 5000, 1000, 7, ["equal", "tiered"])
    for c in doc["cases"]:
        c["policies"].append("tree_rate")
    out = {}
    for tag, args in plans(normalize(canonical(doc))):
        policy = profile(tag)
        if policy:
            out[tag["flow"], tag["objective"], policy] = dict(
                args,
                requests=[dict(x, prompt_tokens=len(CODES[x["id"]]["ids"])) for x in args["requests"]],
            )
    return out


@cache
def rate(block):
    return train(block or None)[0]


def trial(d, term, arm, flow, policy, block=0, *, curve=None, force=None, times=None, transform=None):
    v = curve if curve is not None else rate(block)
    table = dict(fixed=fixed(), shape=v)
    ctx = Contract(*(table[k] for k in PLAN["arms"][arm]))
    args = templates(d)[flow, term, policy]
    if transform:
        from copy import deepcopy

        args = deepcopy(args)
        transform(args)
    calls = []
    events = simulate(**args, registrations=calls, context=ctx, interventions=force, selection_ns=times)
    return events, calls


def summary(events, calls):
    requests = {}
    stats = Counter()
    late = {}
    out = {}
    timings = {}
    for e in events:
        rid, t, ev = e["request_id"], e["t_us"], e["event"]
        if ev == "arrival":
            requests[rid] = (t, e["first_budget_us"], e["period_us"])
            out[rid] = ""
            timings[rid] = []
        if ev == "start":
            stage = e["stage"]
            stats[stage] += 1
            stats[stage + "_cost"] += e["duration_us"]
            if stage == "V":
                b = e["execution"]
                for k in ("L", "mS", "pad", "fallback"):
                    stats[k] += b[k]
        elif ev == "accept":
            stats["hits"] += 1
        elif ev == "commit":
            s, f, p = requests[rid]
            for token in e["tokens"]:
                deadline = s + f + len(out[rid]) * p
                if t > deadline:
                    late.setdefault(rid, len(out[rid]) + 1)
                timings[rid].append(t - s)
                out[rid] += token
    if not events[-1]["covered"] or len(calls) != stats["D"] + stats["V"]:
        raise ValueError("registration/gap")
    lat = {i: s[-1] for i, s in timings.items() if s}
    first = {i: s[0] for i, s in timings.items() if s}
    n = len(lat)
    return dict(
        ok=sorted(lat.keys() - late.keys()),
        late=late,
        ttft=first,
        latency=lat,
        mean=sum(lat.values()) / n if n else None,
        p95=sorted(lat.values())[(95 * n + 99) // 100 - 1] if n else None,
        drain=events[-1]["t_us"],
        **{k: stats[k] for k in ("D", "V", "D_cost", "V_cost", "L", "mS", "pad", "fallback", "hits")},
    )


def shape(e):
    b = e["execution"]
    depths = [[len(p) - len(a["prefix"]) for p in a["paths"]] for a in e["inputs"]]
    return dict(
        H=b["H"], L=b["L"], S=b["S"], head=b["head"], m=len(b["H"]), depths=depths, pad=b["pad"]
    )


def starts(log):
    return [e for e in log if e["event"] == "start" and e["stage"] == "V"]


def pair_example():
    keys, values = samples()
    results = []
    runs = []
    for action in [
        [["S01A", pack([253])], ["S01B", pack([253])]],
        [["S01A", pack([247])], ["S01A", pack([253])]],
    ]:
        log, calls = trial(4902, "equal", "Y", "S01", "tree_rate", force={1: action})
        v = starts(log)[0]
        next_d = next(e for e in log if e["event"] == "start" and e["step"] == 2)
        (key,) = [k for k, r in keys.items() if k.startswith("train/V/") and r == shape(v)]
        a = next(e["analysis"]["winner"] for e in log if e["event"] == "select")
        results.append(
            dict(
                ids=[[i, unpack(p)] for i, p in a["ids"]],
                V=v["duration_us"],
                start=v["t_us"],
                end=v["t_us"] + v["duration_us"],
                N=a["N"],
                T=a["T"],
                out=sum(len(m["prefix"]) for m in next_d["inputs"]),
                roots=[unpack(m["prefix"]) for m in next_d["inputs"]],
                ns=values[key]["pooled"],
                blocks=[values[key][str(b)] for b in PLAN["blocks"]],
                key=key,
            )
        )
        runs.append(dict(events=log, registrations=calls))
    return results, runs


def projected(events):
    for e in events:
        p = e.copy()
        if p["event"] == "scenario":
            p.update(protocol="online-4")
            p.pop("context", None)
            p.pop("admission_proxy", None)
        if p["event"] == "start":
            p.pop("execution", None)
        if p["event"] == "select":
            p.pop("analysis", None)
        if p["event"] == "arrival":
            p.pop("prompt_tokens", None)
        yield p


def delta(x, y):
    return dict(
        saved=sorted(set(x["ok"]) - set(y["ok"])),
        lost=sorted(set(y["ok"]) - set(x["ok"])),
        **{
            k: x[k] - y[k]
            for k in ("mean", "p95", "drain", "L", "mS", "pad", "D_cost", "V_cost", "hits")
        },
    )


def pair(rows):
    records = []

    def compare(u, v, which):
        records.append(
            dict(
                id=u, control=v, comparison=which, n=len(rows[u]["latency"]), **delta(rows[u], rows[v])
            )
        )

    for p in cases():
        d, g, a, f, s, b = p
        if a == "X" and not b:
            compare(label(p), label((d, g, "F", f, s, b)), "X-F")
        if a != "Y":
            continue
        if not b or s == T:
            compare(label(p), label((d, g, "X", f, s, b)), "Y-X")
        if s != T:
            continue
        for control in [AR] if b else PLAN["policies"][:-1]:
            compare(label(p), label((d, g, a, f, control, b)), "Y-" + control)
        if not b:
            candidates = [label((d, g, a, f, k, b)) for k in ("fill", "cap1")]
            best = min(candidates, key=lambda k: (-len(rows[k]["ok"]), rows[k]["drain"], k))
            compare(label(p), best, "Y-best_fixed")
    return records


def digest(blob):
    return sha256(blob).hexdigest()


def write_log(folder, key, run):
    payload = canonical(run).encode()
    with (folder / (key.replace("/", "-") + ".gz")).open("xb") as dest:
        with gzip.GzipFile(filename="", mode="wb", fileobj=dest, mtime=0, compresslevel=1) as f:
            f.write(payload)
    return digest(payload)


def read_log(folder, key):
    with gzip.open(folder / (key.replace("/", "-") + ".gz")) as f:
        return json.load(f)


def main(root):
    root.mkdir()
    raw = root / "raw"
    raw.mkdir()
    pub = root / "tables"
    pub.mkdir()
    frozen, records = scan()
    save(pub / "cuts.gz", records)
    measures = assess()
    example, forces = pair_example()
    save(pub / "S01.gz", forces)
    rows = {}
    ledger = {}
    shapes = defaultdict(list)
    nulls = {}
    wall = []
    for p in cases():
        d, g, a, f, s, b = p
        key = label(p)
        times = []
        events, calls = trial(*p, times=times)
        wall.extend(times)
        run = dict(events=events, registrations=calls)
        result = summary(events, calls)
        rows[key] = result
        for v in starts(events):
            shapes[f"{b}/{d}/{a}/" + ("hold" if f in PLAN["hold"] else "train")].append(
                (shape(v), v["execution"]["fallback"])
            )
        receipt = write_log(raw, key, run)
        trace = digest(canonical([list(projected(events)), calls]).encode())
        ledger[key] = dict(sha256=receipt, projected=trace, events=len(events), jobs=len(calls))
        if not b and a != "F" and s in (AR, "cap1", "fill", "root_only"):
            idx = (d, g, f, s)
            if nulls.setdefault(idx, trace) != trace:
                raise ValueError(("null control", p))
    checks = dict(scan=frozen, example=example, support=support(shapes), holdout=measures)
    dump(pub / "checks.json", checks)
    save(pub / "cells.gz", sorted(rows.items()))
    save(pub / "comparisons.gz", pair(rows))
    save(pub / "ledger.gz", sorted(ledger.items()))
    print(
        "cells",
        len(rows),
        "events",
        sum(x["events"] for x in ledger.values()),
        "jobs",
        sum(x["jobs"] for x in ledger.values()),
        "selection_calls",
        len(wall),
        "selection_ns",
        sum(wall),
        flush=True,
    )
    for d, g in product(PLAN["D"], PLAN["terms"]):
        for a in PLAN["arms"]:
            print(
                d,
                g,
                a,
                [
                    sum(len(rows[label((d, g, a, f, s, 0))]["ok"]) for f in PLAN["flows"])
                    for s in PLAN["policies"]
                ],
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
