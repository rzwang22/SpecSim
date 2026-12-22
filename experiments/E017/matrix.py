"""All timelines (including one-shot reversals) originate in Engine.run."""

import sys, json
from itertools import product
from pathlib import Path
from experiments.E013.work import save, sha, FLOWS, canonical
from experiments.E016.matrix import args as prior
from specsim.staged import Layers
from specsim.switching import execute, control, digest
from specsim.outcomes import outcomes
from specsim.service import observe

P = json.loads(Path(__file__).with_name("plan.json").read_bytes())


def domain():
    for name, arr, fam, tau, flow, term, rule in (
        ("main", ["orig"], P["prices"], P["tau"], FLOWS, P["terms"], P["rules"]),
        ("block", ["orig"], P["blocks"], [0], P["hold"], P["terms"], P["rules"]),
        ("edge", ["orig"], ["4902"], P["edge"], FLOWS, ["equal"], ["L", "IT"]),
        ("jitter", ["burst", "spread", "gap"], ["4902"], P["jitter"], FLOWS, P["terms"], P["rules"]),
    ):
        for k in product(arr, fam, tau, flow, term, rule):
            yield name, k


def name(k, step=None):
    return "-".join(map(str, k)) + ("" if step is None else f"-reverse{step}")


def config(k, step=None):
    a, p, t, f, g, r = k
    x = prior((p, f, g, r), name(k, step))
    x["requests"] = [
        dict(v, arrival_us=u) for v, u in zip(x["requests"], P["arrivals"][a], strict=True)
    ]
    return dict(x, tau=t, source=Layers(x["source"].first, None))


def measure(log):
    row = outcomes(log)
    people = row["people"]
    for v in people.values():
        v.update(delivery=[], late=[], admit=None)
    for x in observe(log)["slo_tokens"]:
        p = people[x["request_id"]]
        p["delivery"].append(x["delivered_us"])
        p["late"].append(x["late_us"])
    jobs = dict.fromkeys(("W", "V", "D1"), 0)
    if "S" in log[0]["resources"]:
        jobs["S"] = 0
    busy = jobs.copy()
    live = None
    end = idle = changes = 0
    acts = []
    bits = dict.fromkeys("ICT", 0)
    for e in log:
        tag, t, s = e["event"], e["t_us"], e["stage"]
        if tag in ("arrival", "admit", "stop"):
            people[e["request_id"]][tag] = t
        if tag == "begin":
            changes += e["changed"]
            acts.append(e["action"])
            for b, v in e["triggers"].items():
                bits[b] += v
        if tag == "start":
            if live or t < end:
                raise ValueError("nonserial")
            idle += t - end
            live = (e["work_id"], s, t)
            jobs[s] += 1
        if tag == "release":
            if not live or live[:2] != (e["work_id"], s) or t <= live[2]:
                raise ValueError("resource")
            busy[s] += t - live[2]
            end, live = t, None
    for v in people.values():
        d = v["delivery"]
        a = v["admit"]
        v.update(
            first=d[0] if d else None,
            last=d[-1] if d else None,
            wait=None if a is None else a - v["arrival"],
            service=d[0] - a if d else None,
        )
        if d and v["wait"] + v["service"] != v["ttft"]:
            raise ValueError("first")
    idle += row["cutoff"] - end
    if live or sum(busy.values()) + idle != row["cutoff"]:
        raise ValueError("time")
    return dict(
        row,
        jobs=jobs,
        busy=busy,
        idle=idle,
        actions="".join(acts),
        ticks=row["cutoff"],
        rounds=len(acts),
        switches=changes,
        triggers=bits,
    )


def trial(k, begin=None):
    kw = config(k, None if begin is None else begin["step"])
    grant = (
        None
        if begin is None
        else [control(dict(begin, case_id=kw["case"]), "A" if begin["action"] == "L" else "L")]
    )
    x = execute(**kw, plan=grant)
    return x, measure(x["events"])


def starts(x):
    return [e for e in x["events"] if e["event"] == "begin"]


def forks(base):
    for f, p in [*((f, "4902") for f in FLOWS), ("S02", "shape")]:
        for contrast in P["pairs"] if p == "4902" else ["IT/L"]:
            l, r = [("orig", p, 0, f, "equal", z) for z in contrast.split("/")]
            a, b = base[l], base[r]
            mismatch = None
            for x, y in zip(a, b):
                if x["frozen"] != y["frozen"] or x["t_us"] != y["t_us"]:
                    raise ValueError("common history")
                if x["action"] != y["action"]:
                    mismatch = x
                    break
            if mismatch is None and len(a) != len(b):
                raise ValueError("noncausal")
            yield l, r, mismatch


def signature(log):
    return digest(
        [
            {k: v for k, v in x.items() if k not in ("case_id", "first_budget_us", "period_us")}
            for x in log
        ]
    )


def run(folder):
    folder.mkdir()
    raw = folder / "raw"
    raw.mkdir()
    cases = []
    index = []
    base = {}
    mirror = {}

    def record(group, k, x, row):
        log = x["events"]
        case = log[0]["case_id"]
        if not log[-1]["covered"] or row["n"]["complete"] != 4:
            raise ValueError(case)
        file = raw / (case + ".gz")
        save(file, [x])
        cases.append([case, row])
        index.append(
            [
                case,
                group,
                list(k),
                len(log),
                len(x["registrations"]),
                sha(file),
                digest(row),
                digest(x["registrations"]),
                digest([log[0]["context"], log[0]["fees"]]),
            ]
        )

    for group, k in domain():
        x, row = trial(k)
        record(group, k, x, row)
        if group != "edge":
            sig = signature(x["events"])
            if mirror.setdefault(k[:4] + k[5:], sig) != sig:
                raise ValueError(("deadline drift", k))
        if k[0] == "orig" and k[2] == 0 and k[4] == "equal":
            base[k] = starts(x)
    seen = set()
    links = []
    for l, r, b in forks(base):
        turn = b["step"] if b else None
        case = name(l, turn) if b else None
        links.append([name(l), name(r), turn, case])
        if b and case not in seen:
            x, row = trial(l, b)
            record("reverse", l, x, row)
            seen.add(case)
    save(folder / "cases.gz", cases)
    save(folder / "manifest.gz", index)
    save(folder / "forks.gz", links)
    print(len(index), len(mirror), len(seen), sum(m[3] for m in index), sum(m[4] for m in index))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
