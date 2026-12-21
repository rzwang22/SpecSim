"""Independent E017 semantic audit. No clock, model or production data adapter."""

import json, sys
from pathlib import Path
from statistics import median
from functools import cache
from experiments.E017.reference import expected
from experiments.E016.reference import rows, digest, check, same, unique, TIMING

BASE = Path(__file__).resolve().parents[2]
CODES = json.loads((BASE / "experiments/E012/codes.json").read_bytes())["prompts"]
PLAN = dict(
    flows=["S01", "S05", "S02", "S03"],
    rules=["A", "L", "IT"],
    rounds=["first", "refill", "last"],
    blocks=[17001, 17002, 17003],
    warm=2,
    pairs=5,
)


def ids(text):
    return [ord(x) - 0xF0000 if x != "␃" else 0 for x in text]


@cache
def calibration():
    keys = unique(rows(TIMING / "keys.gz"))
    refs = {}
    for c, j, s, k in rows(TIMING / "links.gz"):
        if "-ar_single#" in c and s == "V" and k.startswith("train/V/"):
            shape = keys[k]["shape"]
            if shape["m"] == 2:
                check(k == "train/V/" + digest(shape)[:16] and shape["L"] == 2, k)
                refs[k] = shape
    check(len(refs) == 85, "calibration")
    return refs


@cache
def samples():
    out = {}
    for f in PLAN["flows"]:
        for r in PLAN["rules"]:
            _, model = expected(("orig", "4902", 0, f, "equal", r), None)
            log = model["events"]
            last = max(e["step"] for e in log)
            refill = next(e["step"] + 1 for e in log if e["event"] == "admit" and e["step"])
            for j, kind in zip([1, refill, last], PLAN["rounds"], strict=True):
                part = [e for e in log if e["step"] == j]
                starts = {x["stage"]: x for x in part if x["event"] == "start"}
                m = []
                for x in starts["V"]["inputs"]:
                    i = x["request_id"]
                    n = len(x["prefix"])
                    pre = ids(x["prefix"])
                    own = [e for e in part if e["request_id"] == i]
                    m.append(
                        dict(
                            id=i,
                            x=CODES[i]["ids"] + pre,
                            prefix=pre,
                            paths=[ids(p[n:]) for p in x["paths"]],
                            pool=[
                                [ids(z[n:]), w]
                                for e in own
                                if e["event"] == "read"
                                for z, w in e["nodes"]
                            ],
                            reads=[ids(e["token"])[0] for e in own if e["event"] == "target_read"],
                            commit=ids(next(e["prefix"] for e in own if e["event"] == "commit")[n:]),
                        )
                    )
                out[f"{f}/{r}/{j}"] = dict(
                    kind=kind,
                    mode="L" if "D1" in starts else "A",
                    members=m,
                    pred={s: e["duration_us"] for s, e in starts.items()},
                    shape={
                        s: [len(m), max(len(a["x"]) + (len(a["paths"]) if s == "V" else 0) for a in m)]
                        for s in starts
                    },
                    winner=next((e["winner"] for e in part if e["event"] == "select"), None),
                )
    return out


def timing(info, head, stage, tag):
    fields = {"calls", "head", "forward", "read", "total"} | (
        {"build", "select"} if stage == "D1" else set()
    )
    check(type(info) is dict and set(info) == fields, (tag, "timing fields"))
    for k in fields:
        check(type(info[k]) is int and info[k] > 0, (tag, k))
    check(info["calls"] == 1, (tag, "calls"))
    check(info["head"] == head, (tag, "head"))
    check(info["total"] >= info["read"] + info["forward"], (tag, "total"))


def audit(data):
    env, cases, ans, errors, *measure = data
    same(env["plan"], PLAN, "protocol")
    check(
        set(env)
        == set("plan refs platform machine python torch threads interop dtype attention cache".split()),
        "environment",
    )
    for k, v in dict(
        dtype="torch.float32", threads=1, interop=1, cache=False, attention="eager"
    ).items():
        same(env[k], v, k)
    for k in ("platform", "machine", "python", "torch"):
        check(type(env[k]) is str and env[k], k)
    refs = calibration()
    same(env["refs"], refs, "reference keys")
    same(errors, [], "errors")
    cases0 = samples()
    check(set(cases) == set(cases0), "round keys")
    head = {(k, "V"): v["head"] for k, v in refs.items()}
    unknown = 0
    for k, z in cases0.items():
        same(sorted(cases[k]), sorted(z), (k, "fields"))
        for field, val in z.items():
            same(cases[k][field], val, (k, field))
        for a, (m, s) in z["shape"].items():
            head[k, a] = m * s
            key = k + "/" + a
            check(key in ans, key)
            if a == "D1":
                same(ans[key], [x["pool"] for x in z["members"]], (key, "pool"))
            else:
                check(len(ans[key]) == m, (key, "rows"))
                for x, v in zip(z["members"], ans[key], strict=True):
                    check(
                        type(v) is list
                        and len(v) == 1 + len(x["paths"])
                        and all(type(t) is int and 0 <= t < 50277 for t in v),
                        (key, x["id"], "shape/vocab"),
                    )
                    reached = [v[0]]
                    if [v[0]] in x["paths"] and len(x["prefix"]) < 11:
                        reached.append(v[1 + x["paths"].index([v[0]])])
                    same(reached, x["reads"], (key, x["id"], "read"))
                    same(reached, x["commit"], (key, x["id"], "commit"))
                    unknown += len(v) - len(reached)
    check(set(ans) == {k + "/" + a for k, a in head if k in cases}, "answer keys")
    table = {}
    for b, j, k, a, info in measure:
        key = (b, j, k, a)
        check(
            type(b) is int
            and b in PLAN["blocks"]
            and type(j) is int
            and j in range(5)
            and (k, a) in head
            and key not in table,
            (key, "identity"),
        )
        timing(info, head[k, a], a, key)
        table[key] = info["total"]
    check(len(table) == 15 * len(head), "missing repetition")
    summary = {}
    for b in PLAN["blocks"]:
        stats = {}
        for k, a in head:
            ns = [table[b, j, k, a] for j in range(5)]
            m = median(ns)
            stats[k, a] = [m, median(abs(t - m) for t in ns)]
        den = median(stats[k, "V"][0] for k in refs)
        err = {}
        paired = {}
        for a in ["V", "D1"]:
            keys = [k for k in cases0 if (k, a) in stats]
            err[a] = round(
                100
                * sum(abs(5000 * stats[k, a][0] - den * cases0[k]["pred"][a]) for k in keys)
                / sum(5000 * stats[k, a][0] for k in keys),
                2,
            )

        def roots(k):
            return [[m["id"], m["prefix"]] for m in cases0[k]["members"]]

        for k, z in cases0.items():
            if z["mode"] != "L":
                continue
            for i in cases0:
                if "/A/" in i and roots(k) == roots(i):
                    dif = [
                        table[b, j, k, "V"] + table[b, j, k, "D1"] - table[b, j, i, "V"]
                        for j in range(5)
                    ]
                    paired[k] = [i, median(dif), median(abs(d - median(dif)) for d in dif)]
        summary[b] = dict(
            den=den, wape=err, med_mad={k + "/" + a: v for (k, a), v in stats.items()}, paired=paired
        )
    return dict(
        samples=len(cases), answers=len(ans), unvisited=unknown, rows=len(table), summary=summary
    )


def validate(file):
    try:
        return audit(rows(file))
    except (TypeError, IndexError, KeyError, AttributeError) as exc:
        raise ValueError("legacy data") from exc


def report():
    data = BASE / "results/E017"
    x = validate(data / "cpu.gz")
    print(x["samples"], x["answers"], x["rows"], "unvisited", x["unvisited"])
    nums = (data / "cpu.txt").read_text().splitlines()[3:]
    for b, v in x["summary"].items():
        check(f"den {b} {v['den']}" in nums, "denominator")
        for row in nums:
            if row.startswith(str(b) + " "):
                fields = row.split()
                same(list(map(int, fields[6:8])), v["med_mad"]["/".join(fields[1:3])], "median MAD")
        for k, (i, m, d) in v["paired"].items():
            check(f"|{b}|{k}|{i}|{m}|{d}|" in (data / "people.md").read_text(), "paired")
        check(
            f"{v['wape']['D1']:.2f}% / {v['wape']['V']:.2f}%" in (BASE / "reports/E017.md").read_text(),
            "WAPE",
        )
        print(b, v["den"], v["wape"], len(v["paired"]))


if __name__ == "__main__":
    report()
