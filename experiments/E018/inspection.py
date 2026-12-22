"""Reconstruct the historical CPU evidence independently from raw integers."""

from collections import Counter, defaultdict
from functools import cache
from experiments.E014.reference import check, same, rows, RESULT, pack
from experiments.E016.reference import Y, pick
from .legacy import CODES, ids
from .options import options


def truth(contexts):
    table = {}
    for prompt, tokens in contexts:
        for n, t in enumerate(tokens):
            key = tuple(prompt + tokens[:n])
            check(table.setdefault(key, t) == t, ("conflicting target", key))
    return table


@cache
def original():
    return truth(
        (CODES[r["id"]]["ids"], r["tokens"]) for r in rows(RESULT / "E012/trace/targets.jsonl.gz")
    )


def roots(w):
    gold = original()
    out = {}
    for k, batch in w["cal"].items():
        out[k] = []
        for x, p in batch:
            check(not p and tuple(x) in gold, (k, "calibration context"))
            out[k].append([gold[tuple(x)]])
    return out


def inspect(w, data, *, corpus=None):
    codes, targets, extra = corpus if corpus is not None else (CODES, Y, [])
    env = data["env"]
    required = dict(
        python="3.12.13",
        torch="2.7.1",
        threads=1,
        interop=1,
        device="cpu",
        cache=False,
        attention="eager",
        dtype="torch.float32",
    )
    for k in ("machine", "platform"):
        check(isinstance(env[k], str) and env[k], k)
        required[k] = env[k]
    same(env, required, "backend")
    baseline = {}
    for r in rows(RESULT / "E012/trace/trees.jsonl.gz"):
        q = next(x for x in r["queries"] if not x["branch"])
        baseline[r["id"], len(r["prefix"])] = sorted(q["edges"], key=lambda x: x["rank"])
    for r in extra:
        for j, d in enumerate(r["draft"]):
            baseline[r["id"], j] = [dict(v, q=v["u"] // 1000) for v in d["edges"]]
    links = defaultdict(set)
    logical = {}
    for job in w["jobs"]:
        k = job["key"]
        links[k].add(job["case"])
        logical[k] = job["logical"]
    refs = roots(w)
    counts = Counter()
    errors = []
    changed = defaultdict(set)
    repeats = defaultdict(set)
    for row in sorted(data["records"], key=lambda x: x["at"]):
        b, j, k = [row[z] for z in ("block", "rep", "name")]
        key = w["copies"].get(k, k)
        repeats[key].add(row["answer"])
        actual = data["answers"][row["answer"]]
        if k in refs:
            same(actual, refs[k], (b, j, k, "calibration roots"))
            counts["cal_range"] += len(actual)
            continue

        def compare(i, field, a, r):
            counts[field] += 1
            if a != r:
                errors.append([b, j, k, i, field, a, r])
                changed[field].update(links[key])

        stage, items = logical[key]
        if stage == "V":
            for (i, n, paths), out in zip(items, actual, strict=True):
                target = ids(targets[i])
                check(
                    len(out) == len(paths) + 1 and all(type(z) is int and 0 <= z < 50277 for z in out),
                    k,
                )
                compare(i, "root", out[0], target[n])
                counts["unvisited"] += len(paths)
                if [target[n]] in paths and n + 1 < len(target):
                    compare(i, "child", out[1 + paths.index([target[n]])], target[n + 1])
                    counts["unvisited"] -= 1
            continue
        states = {}
        for (i, n, _), edges in zip(items, actual["edges"], strict=True):
            p = targets[i][:n]
            pool = {}
            for (z, u), ref in zip(edges, baseline[i, n], strict=True):
                check(type(z) is type(u) is int and 0 <= z < 50277 and u >= 0, k)
                pool[p + pack([z])] = u // 1000
                compare(i, "top", z, ref["id"])
                compare(i, "ppm", u, ref["u"])
                compare(i, "q", u // 1000, ref["q"])
            check(len(pool) == 2 and sum(u for _, u in edges) <= 1000000, k)
            states[i] = (p, len(codes[i]["ids"]) + n, pool)
        same(actual, dict(edges=actual["edges"], winner=options(states, 1994)[0]), k)
        ref = {}
        for i, n, _ in items:
            p = targets[i][:n]
            choices = {p + pack([z["id"]]): z["q"] for z in baseline[i, n]}
            ref[i] = (p, len(codes[i]["ids"]) + n, choices)
        old = (
            options(ref, 1994)[0]
            if corpus is not None
            else pick(tuple(sorted((i, n) for i, n, _ in items)), "L", "4902", 1994)
        )
        for field in ("ids", "N"):
            compare("*", field, actual["winner"][field], old[field])
    paths = set().union(*(changed[z] for z in ("top", "ids", "root", "child")))
    public = paths | changed["q"] | changed["N"]
    total = len(set().union(*links.values()))
    return dict(
        counts=counts,
        mismatch=errors,
        affected=sorted(public),
        closed=total - len(public),
        ppm_closed=total - len(public | changed["ppm"]),
        path_closed=total - len(paths),
        changes=sorted(paths),
        unstable=sorted(k for k, v in repeats.items() if len(v) > 1),
    )
