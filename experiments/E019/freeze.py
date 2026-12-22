"""Pre-timing physical identity and P ledger. No measured cost input."""

from random import Random
from collections import Counter
from itertools import product
from experiments.E013.work import FLOWS, save, sha, read
from experiments.E018.bench import work as historic
from specsim.priced import physical, digest, LAYOUT
from experiments.E018.event_check import inspect
from .collect import PLAN
from .engine import N, ROOT, trial, label, TAU
from .loss import objective


def bridge():
    jobs = [
        e["physical_key"]
        for f in FLOWS
        for e in trial(f, "A", 0, 0, None)[0]["events"]
        if e["event"] == "start"
    ]
    x = set(jobs)
    a = set(historic()["keys"])
    b = {digest([LAYOUT, "V", rows]) for rows in historic()["cal"].values()}
    return [len(jobs), len(x), len(x & a), len(x - a), len(x & a & b), len(x - a - b)]


def freeze():
    jobs = []
    keys = {}
    copies = {}
    records = []
    ledger = {}
    rules = PLAN["arms"]
    for group, t in product((FLOWS, N), TAU):
        costs = {f: {} for f in group}
        rows = []
        for f, r in product(group, rules):
            raw, z = trial(f, r, 0, t, None)
            if inspect(raw, ledger) != z:
                raise ValueError("P replay")
            costs[f][r] = z["ticks"]
            rows.append([label(f, r, 0, t), digest(raw), z])
            if t:
                continue
            for e in raw["events"]:
                if e["event"] != "start":
                    continue
                s = e["stage"]
                desc = physical(s, e["bindings"], e["queries" if s == "D1" else "inputs"])
                k = e["physical_key"]
                if digest(desc) != k or keys.setdefault(k, desc) != desc:
                    raise ValueError(k)
                logical = [
                    s,
                    [
                        [src, len(x) - len(prompt), paths]
                        for (_, src, prompt), (x, paths) in zip(e["bindings"], desc[2], strict=True)
                    ],
                ]
                jobs.append(
                    dict(
                        case=label(f, r, 0, t),
                        step=e["step"],
                        stage=s,
                        key=k,
                        logical=logical,
                        pred=e["charged"],
                    )
                )
                if e["step"] == 1 and [r, s] in PLAN["bench"]["replicas"]:
                    copies[f + "-" + s] = k
        decisions = []
        for arms in (rules[1:], rules):
            v = {f: {a: u[a] for a in arms} for f, u in costs.items()}
            decisions.append(objective(v, v, dict.fromkeys(group, 1)))
        records.append([group[0][0], t, rows, decisions])
    cal = historic()["cal"]
    tasks = sorted(keys) + sorted(cal) + sorted(copies)
    order = []
    for b in PLAN["bench"]["blocks"]:
        rng = Random(b)
        for j in range(PLAN["bench"]["pairs"]):
            run = list(tasks)
            rng.shuffle(run)
            order.append([b, j, run])
    return dict(
        models=PLAN["models"],
        protocol=PLAN["bench"],
        keys=keys,
        cal=cal,
        copies=copies,
        order=order,
        jobs=jobs,
    ), records


if __name__ == "__main__":
    print("bridge", bridge())
    w, rows = freeze()
    save(ROOT / "work.gz", [w])
    save(ROOT / "prediction.gz", rows)
    for g, t, _, z in rows:
        print(g, t, z[-1]["P"], [x["choice"] for x in z])
    print(
        "jobs",
        Counter(x["stage"] for x in w["jobs"]),
        "keys",
        Counter(x[1] for x in w["keys"].values()),
    )
    print(
        "cal",
        len(w["cal"]),
        "replicas",
        len(w["copies"]),
        "samples",
        sum(len(xs) for b, j, xs in w["order"]),
    )
    for k in ["trace", "work", "prediction"]:
        print(k, sha(ROOT / (k + ".gz")))
