"""Engine experiments. Counterfactual tables are constructed only after the last release."""

import json, sys
from pathlib import Path
from itertools import product
from hashlib import sha256
from experiments.E013.work import save, canonical, dump
from experiments.E015 import inputs as old
from specsim.staged import execute
from specsim.outcomes import outcomes
from specsim.service import observe
from .bounds import certificate, witness, options, grant
from .fit import fit, scalar, BLOCKS
from .inputs import arguments, FLOWS
from .scan import sweep
from .sensitivity import errors, isolate

PLAN = json.loads(Path(__file__).with_name("plan.json").read_bytes())


def matrix():
    for family in list(map(str, PLAN["prices"])) + ["shape"] + list(map(str, PLAN["blocks"])):
        flows = PLAN["hold"] if family.isdigit() and int(family) in BLOCKS else FLOWS
        yield from product([family], flows, PLAN["terms"], PLAN["protocols"])


def args(key, case=None):
    family, f, term, rule = key
    block = int(family) if family in map(str, BLOCKS) else None
    v, d, _ = fit(block)
    if family.startswith("total"):
        p = int(family[5:])
        d = dict(scalar(p), total=p) if rule == "F" else dict(a=p, b=1)
    elif family.startswith("scan"):
        d = dict(a=int(family[4:]), b=1)
    elif not block and family != "shape":
        d = scalar(int(family))
    return arguments(case or "-".join(key), f, term, rule, v, d)


def stats(log):
    result = outcomes(log)
    for p in result["people"].values():
        p.update(late=[], delivery=[])
    for row in observe(log)["slo_tokens"]:
        r = result["people"][row["request_id"]]
        r["late"].append(row["late_us"])
        r["delivery"].append(row["delivered_us"])
    starts = {}
    physical = {k: dict(count=0, busy=0, pad=0, width=0, positions=0) for k in ("D1", "D2", "V")}
    selected = [0, 0]
    accepted = [0, 0]
    rounds = deep = used = improved = 0
    for e in log:
        kind = e["event"]
        k = e["stage"]
        if kind == "start":
            starts[e["work_id"]] = e["t_us"]
            cell = physical[k]
            cell["count"] += 1
            q = e["execution"] if k == "V" else e["quote"]
            cell["pad"] += q["pad"]
            cell["width"] += q["S" if k == "V" else "width"]
            cell["positions"] += q["mS"] if k == "V" else q["width"] * q["n"]
            if k == "V":
                rounds += 1
                layers = [len(p) - len(x["prefix"]) for x in e["inputs"] for p in x["paths"]]
                deep += 2 in layers
                for j in layers:
                    selected[j - 1] += 1
        elif kind == "release":
            physical[k]["busy"] += e["t_us"] - starts.pop(e["work_id"])
        elif kind == "accept":
            depth = len(e["path"]) - len(e["branch_id"])
            accepted[depth - 1] += 1
            used += depth == 2
        elif kind == "extension":
            w = e["shallow"]
        elif kind == "select" and e["rho2"]:
            a, b = e["rho2"]
            improved += a * w["T"] > b * w["N"]
    return dict(
        result,
        ticks=log[-1]["t_us"],
        rounds=rounds,
        physical_jobs=physical,
        expanded=physical["D2"]["count"],
        improved=improved,
        deep=deep,
        used=used,
        selected=selected,
        accepted=accepted,
    )


def trial(key, case=None, plan=None):
    raw = execute(**args(key, case), plan=plan)
    if not raw["events"][-1]["covered"]:
        raise ValueError("formal gap")
    return raw, stats(raw["events"])


def flips(key, raw):
    for e in raw["events"]:
        if e["event"] == "begin":
            roots = e["frozen"]
        if e["event"] == "extension" and e["action"]:
            case = f"flip/{e['case_id']}-{e['step']}"
            yield trial(key, case, [grant(case, e["step"], "extend", roots, False)])


def forks(key, raw):
    family, f, term, rule = key
    req = old.inputs()[f]
    ranks = {r["id"]: i for i, r in enumerate(req)}
    for e in raw["events"]:
        if e["event"] == "begin":
            active = tuple(sorted((ranks[x["request_id"]], len(x["root"])) for x in e["frozen"]))
        if e["event"] != "extension":
            continue
        shallow = e["shallow"]
        full = better = None
        if e["extra"]:
            fees = dict(a=shallow["T"] - shallow["V"], b=e["extra"]["ticks"])
            full = options(req, active, args(key)["curve"], fees)["F"]
            n, t = e["upper"]
            if n * full["T"] < full["N"] * t:
                raise ValueError("upper violated")
            better = full["N"] * shallow["T"] > full["T"] * shallow["N"]
        yield [e["case_id"], e["step"], e["action"], better, full]


def signature(log):
    return [
        [(x["request_id"], x["prefix"], x["paths"]) for x in e["inputs"]]
        for e in log
        if e["event"] == "start" and e["stage"] == "V"
    ]


def digest(v):
    return sha256(canonical(v).encode()).hexdigest()


def run(out):
    out.mkdir()
    (out / "raw").mkdir()
    (out / "tables").mkdir()
    rows = []
    index = []
    oracle = []
    cf = []
    detail = []
    main = {}

    def record(key, raw, row, category):
        log = raw["events"]
        case = log[0]["case_id"]
        name = case.replace("/", "_") + ".gz"
        save(out / "raw" / name, [raw])
        index.append(
            [
                case,
                list(key),
                category,
                name,
                len(log),
                len(raw["registrations"]),
                digest(raw),
                digest(raw["registrations"]),
                digest(row),
            ]
        )
        rows.append([case, row])
        return case

    for key in matrix():
        family, f, g, r = key
        raw, row = trial(key)
        case = record(key, raw, row, "matrix")
        main[key] = row
        if r == "U":
            cf.extend(forks(key, raw))
        if g == "equal" and family == "4902":
            detail.append([case, signature(raw["events"])])
        if g == "tiered":
            base = main[family, f, "equal", r]
            if any(base[k] != row[k] for k in row if k != "people") or any(
                row["people"][i]["delivery"] != base["people"][i]["delivery"] for i in base["people"]
            ):
                raise ValueError("deadline effect")
        if g == "equal" and r == "U" and family == "4902":
            for v, x in flips(key, raw):
                record(key, v, x, "flip")

    # Low-price counterexample selected only from realized paired effects.
    def harm():
        for f in FLOWS:
            key = ("2000", f, "equal", "U")
            u = main[key]["people"]
            l = main[key[:-1] + ("L",)]["people"]
            raw, _ = trial(key)
            for i in sorted(u):
                if u[i]["response"] <= l[i]["response"]:
                    continue
                for v, x in flips(key, raw):
                    if x["people"][i]["response"] < u[i]["response"]:
                        return [
                            i,
                            record(key, v, x, "flip"),
                            l[i]["response"],
                            u[i]["response"],
                            x["people"][i]["response"],
                        ]

    negative = harm()
    atomic = []
    for f, p, r in product(FLOWS, PLAN["ablation"], "LF"):
        key = (f"total{p}", f, "equal", r)
        raw, row = trial(key)
        record(key, raw, row, "ablation")
        if p == 4902 and r == "F":
            oldraw, _ = old.run(old.arguments("atomic", f, p, rule="S"))
            sig = signature(raw["events"])
            match = sig == signature(oldraw["events"])
            natural = dict(detail)[f"4902-{f}-equal-F"] == sig
            atomic.append(
                [
                    f,
                    match,
                    natural,
                    oldraw["events"][-1]["t_us"],
                    row["ticks"],
                    main["4902", f, "equal", "F"]["ticks"],
                ]
            )
    grid = sweep(range(PLAN["scan"][0], PLAN["scan"][1] + 1))
    for p, f in product(PLAN["actual"], FLOWS):
        key = (f"scan{p}", f, "equal", "L")
        raw, row = trial(key)
        record(key, raw, row, "scan")
        if row["ticks"] != grid[p - grid[0][0]][1 + FLOWS.index(f)]:
            raise ValueError("first price discrepancy", key)
    for domain, f in product(("AL", "ALF"), FLOWS):
        c = certificate(f, domain)
        oracle.append(c)
        raw = witness(c)
        record(("4902", f, "equal", "U"), raw, stats(raw["events"]), "oracle")
    save(out / "proof.gz", oracle)
    save(out / "tables" / "cases.gz", rows)
    save(out / "tables" / "forks.gz", cf)
    save(out / "tables" / "scan.gz", grid)
    dump(
        out / "tables" / "diagnostic.json",
        dict(negative=negative, atomic=atomic, errors=errors(), isolation=isolate(out / "stress")),
    )
    dump(out / "tables" / "fit.json", {str(b or 0): fit(b)[2] for b in [None, *BLOCKS]})
    save(out / "manifest.gz", index)
    print(
        "generated",
        len(main),
        len(index),
        len(cf),
        negative,
        "events",
        sum(x[4] for x in index),
        flush=True,
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
