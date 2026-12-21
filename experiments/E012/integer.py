"""Independent integer oracle. No engine, selector, projection, adapter or ML imports."""

from collections import defaultdict, Counter
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import gzip
import json
import math
import sys

BASE = Path(__file__).resolve().parent


def need(ok, label):
    if not ok:
        raise ValueError(label)


def stringify(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def unique(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), "duplicate key")
    return obj


def read(p):
    with gzip.open(p, "rt") as f:
        return [json.loads(line, object_pairs_hook=unique) for line in f]


def token(i):
    need(type(i) is int and i in range(50277), "token id")
    return i


def ids(a):
    need(type(a) is list, "integer sequence")
    return [token(i) for i in a]


def decode(s):
    need(type(s) is str and chr(983040) not in s, "encoded path")
    return [0 if ord(c) == 9219 else token(ord(c) - 983040) for c in s]


def fields(r, names):
    need(type(r) is dict and set(r) == set(names.split()), "record schema")


def number(v):
    return type(v) in (float, int) and math.isfinite(v) and v >= 0


def raw_order(raw, valid):
    need(
        len(raw) == len(valid)
        and len(set(raw)) == len(raw)
        and all(type(i) is int and 0 <= i < 50304 for i in raw),
        "raw logits",
    )
    visible = [i for i in raw if i < 50277]
    need(visible == valid[: len(visible)], "mask ordering")


def reference(trace):
    plan = json.loads((BASE / "plan.json").read_bytes())
    codes = json.loads((BASE / "codes.json").read_bytes())["prompts"]
    need(list(plan["prompts"]) == list(codes) and len(codes) == 32, "prompt order")
    trees = read(trace / "trees.jsonl.gz")
    targets = read(trace / "targets.jsonl.gz")
    answers, forest = {}, {}
    for r in targets:
        fields(r, "id binding tokens steps causal margins stop")
        name = r["id"]
        need(name in codes and name not in answers, "target ownership")
        key = [name, plan["prompts"][name], ids(codes[name]["ids"]), plan["models"]]
        need(
            sha256(stringify(key).encode()).hexdigest() == r["binding"] == codes[name]["binding"],
            "binding",
        )
        y = ids(r["tokens"])
        need(0 < len(y) <= 12 and 0 not in y[:-1] and ids(r["causal"]) == y, "greedy reference")
        need(
            r["stop"] == ("eos" if y[-1] == 0 else "limit") and (len(y) == 12 or y[-1] == 0),
            "termination",
        )
        for i, s, m in zip(y, r["steps"], r["margins"], strict=True):
            fields(s, "raw margin")
            raw_order([s["raw"]], [i])
            need(number(m) and number(s["margin"]), "target margins")
        answers[name] = y
    need(answers.keys() == codes.keys(), "missing answer")
    for r in trees:
        fields(r, "id binding prefix queries")
        name = r["id"]
        need(name in codes and codes[name]["binding"] == r["binding"], "query identity")
        prefix = tuple(ids(r["prefix"]))
        key = (name, prefix)
        need(key not in forest and len(prefix) < 12, "reused root")
        lookups = {}
        for q in r["queries"]:
            fields(q, "branch raw margin boundary edges")
            branch = tuple(ids(q["branch"]))
            need(branch not in lookups and len(branch) <= 1 and 0 not in branch, "branch input")
            edges = q["edges"]
            need(
                len(edges) == 2 - len(branch) and number(q["margin"]) and number(q["boundary"]),
                "top count",
            )
            for e in edges:
                fields(e, "id rank logit p u q")
                token(e["id"])
                need(
                    type(e["rank"]) is int
                    and type(e["logit"]) is float
                    and math.isfinite(e["logit"])
                    and number(e["p"])
                    and 0 < e["p"] <= 1
                    and type(e["u"]) is int
                    and int(e["p"] * 10**6) == e["u"]
                    and type(e["q"]) is int,
                    "edge probability",
                )
            ordered = sorted(edges, key=lambda e: (-e["logit"], e["id"]))
            need([e["rank"] for e in ordered] == list(range(1, len(edges) + 1)), "frozen ranking")
            need(
                len(set(e["id"] for e in ordered)) == len(edges)
                and sum(e["p"] for e in edges) <= 1 + 1e-14
                and sum(e["u"] for e in edges) <= 10**6,
                "mass",
            )
            raw_order(q["raw"], [e["id"] for e in ordered])
            if not branch:
                a, b = ordered
                need(
                    a["logit"] - b["logit"] == q["margin"]
                    and math.isclose(a["p"] * math.exp(-q["margin"]), b["p"], rel_tol=1e-11),
                    "sibling odds",
                )
            else:
                need(q["margin"] == q["boundary"], "branch margin")
            # Independently bracket total mass using the largest omitted probability.
            k=len(ordered)
            need(ordered[0]["p"]>=1/50277-2e-12, "top below mean")
            first_missing=math.exp(math.log(ordered[-1]["p"])-q["boundary"])
            total=sum(e["p"] for e in ordered)
            need(total+first_missing<=1+2e-12 and total+(50277-k)*first_missing>=1-2e-12,
                 "infeasible missing mass")
            lookups[branch] = ordered
        need(() in lookups, "no primary call")
        need(
            set(lookups) == {()} | {(e["id"],) for e in lookups[()] if e["id"] and len(prefix) < 11},
            "off-target branch missing",
        )
        pool = {}
        for i, e in enumerate(lookups[()]):
            top = prefix + (e["id"],)
            need(e["q"] == e["u"] // 1000, "depth 1")
            pool[top] = (e["q"], (600, 300)[i])
            for child in lookups.get((e["id"],), []):
                need(child["q"] == e["u"] * child["u"] // 10**9 and child["q"] <= e["q"], "depth 2")
                pool[top + (child["id"],)] = (child["q"], (360, 180)[i])
        forest[key] = pool
    need(
        set(forest) == {(k, tuple(y[:j])) for k, y in answers.items() for j in range(len(y))},
        "root coverage",
    )
    return answers, forest


def pool_for(ref, name, prefix, mode):
    pool = ref[1][name, tuple(prefix)]
    return {
        p: (q if mode == "prob" or (not q and mode == "positive") else rank)
        for p, (q, rank) in pool.items()
    }


def descend(y, prefix, paths, limit):
    out = []
    current = prefix.copy()
    while len(current) < limit and (not current or current[-1] != 0):
        if len(current) >= len(y):
            return out, [], "target_uncovered"
        children = {p[-1] for p in paths if list(p[:-1]) == current}
        t = y[len(current)]
        if t not in children:
            return out, [t], "correction" if children else ("bonus" if out else "ar")
        current = current + [t]
        out.append(current)
    return out, [], "accepted"


def walk(ref, tag, log):
    """Integer path checks in addition to the independent E011 event grammar."""
    flow, mode = tag["flow"], tag["study"]
    ar = tag["policy"] == "ar_single"
    current = {flow + c: [] for c in "ABCD"}
    steps = defaultdict(list)
    for i, e in enumerate(log, 1):
        need(e["seq"] == i and e["case_id"] == tag["case_id"], "event identity")
        steps[e["step"]].append(e)
    counts = Counter()
    roots = set()
    for step, events in steps.items():
        if not step:
            continue

        def pick(kind, who=None, stage=None):
            return [
                e
                for e in events
                if e["event"] == kind
                and (not who or e["request_id"] == who)
                and (not stage or e["stage"] == stage)
            ]

        def one(*a, **kw):
            (x,) = pick(*a, **kw)
            return x

        starts = pick("start")
        need([e["stage"] for e in starts] == (["V"] if ar else ["D", "V"]), "physical path")
        v = starts[-1]
        members = v["members"]
        need(
            members == [a["request_id"] for a in v["inputs"]] and len(set(members)) == len(members),
            "V slots",
        )
        chosen = defaultdict(list)
        if not ar:
            d = starts[0]
            ready = one("release", stage="D")
            selection = one("select")
            need(
                d["members"] == members
                and d["duration_us"] == 2
                and d["t_us"] + 2 == ready["t_us"] == selection["t_us"] == v["t_us"]
                and ready["seq"] < one("prepared")["seq"] < selection["seq"] < v["seq"],
                "D lifecycle",
            )
            for item in selection["picks"]:
                need(item["producer"] == d["work_id"] and item["request_id"] in members, "pick identity")
                chosen[item["request_id"]].append(tuple(decode(item["path"])))
        total = 0
        rows = []
        sync = one("sync")
        released = one("release", stage="V")
        for a in v["inputs"]:
            who = a["request_id"]
            prefix = current[who]
            paths = [tuple(decode(p)) for p in a["paths"]]
            need(
                decode(a["prefix"]) == prefix
                and paths == chosen[who]
                and a["remaining"] == 12 - len(prefix),
                "committed root",
            )
            need(len(set(paths)) == len(paths) and a["rows"] == len(paths) + 1 <= 3, "row cap")
            total += a["rows"]
            rows.append(a["rows"])
            if not ar:
                read_d = one("draft_read", who)
                roots.add((who, tuple(prefix)))
                need(
                    ready["seq"] < read_d["seq"] < selection["seq"]
                    and read_d["t_us"] == ready["t_us"]
                    and decode(read_d["snapshot"]["prefix"]) == prefix,
                    "draft access",
                )
                pool = pool_for(ref, who, prefix, mode)
                live = {}
                for n in read_d["nodes"]:
                    path = tuple(decode(n["path"]))
                    need(
                        path in pool
                        and path not in live
                        and pool[path] == n["score"]
                        and n["producer"] == d["work_id"]
                        and n["request_id"] == who
                        and decode(n["token"]) == [path[-1]],
                        "published node",
                    )
                    live[path] = n["node_id"]
                need(live.keys() == pool.keys() and len(set(live.values())) == len(live), "published set")
                for n in read_d["nodes"]:
                    p = tuple(decode(n["path"]))
                    need(n["parent_id"] == live.get(p[:-1]), "parent binding")
                seen = set()
                for n in pick("pending", who):
                    p = tuple(decode(n["path"]))
                    need(
                        p in pool
                        and p not in seen
                        and (list(p[:-1]) == prefix or p[:-1] in seen)
                        and n["producer"] == d["work_id"]
                        and n["node_id"] == live[p]
                        and read_d["seq"] < n["seq"] < selection["seq"],
                        "publication order",
                    )
                    seen.add(p)
                need(
                    seen == set(pool)
                    and all(p in seen and (list(p[:-1]) == prefix or p[:-1] in paths) for p in paths),
                    "ancestor closure",
                )
                retired = pick("retire", who)
                need(
                    len(retired) == len(pool)
                    and {tuple(decode(e["path"])) for e in retired} == seen
                    and all(e["producer"] == d["work_id"] and e["seq"] > sync["seq"] for e in retired),
                    "retirement",
                )
            y = ref[0][who]
            matches, extra, reason = descend(y, prefix, paths, 12)
            emitted = [p[-1] for p in matches] + extra
            verdict = one("verdict", who)
            need(
                [decode(z) for z in verdict["matched"]] == matches
                and decode(verdict["extra"]) == extra
                and verdict["reason"] == reason,
                "integer verdict",
            )
            reads = pick("target_read", who)
            need(
                len(reads) == len(emitted)
                and all(
                    e["offset"] == len(prefix) + i
                    and decode(e["token"]) == [emitted[i]]
                    and released["seq"] < e["seq"] < verdict["seq"]
                    and e["t_us"] == released["t_us"]
                    for i, e in enumerate(reads)
                ),
                "target access",
            )
            need([decode(e["path"]) for e in pick("accept", who)] == matches, "accepted chain")
            commit = one("commit", who)
            current[who] = prefix + emitted
            need(
                decode(commit["prefix"]) == current[who]
                and decode("".join(commit["tokens"])) == emitted
                and commit["seq"] > sync["seq"]
                and commit["t_us"] == sync["t_us"],
                "integer delivery",
            )
            counts.update(tokens=len(emitted), accepted=len(matches))
            counts[reason] += 1
        shape = v["execution"]
        physical = total if tag["model"] == "fixed" else next(b for b in (1, 2, 4, 8) if b >= total)
        us = 5 if tag["model"] == "fixed" else 1 + 2 * physical
        need(
            total <= 4
            and (shape["L"], shape["member_rows"], shape["P"], shape["H"])
            == (total, rows, physical, physical - total)
            and not shape["fallback"]
            and v["duration_us"] == us
            and v["t_us"] + us == released["t_us"] == sync["t_us"],
            "V charge",
        )
        counts.update(rounds=1, physical=physical, logical=total)
    stops = [e for e in log if e["event"] == "stop"]
    need(len(stops) == 4 and {e["request_id"] for e in stops} == set(current), "stop coverage")
    for e in stops:
        k = e["request_id"]
        need(
            decode(e["prefix"]) == current[k] == ref[0][k]
            and e["reason"] == ("eos" if current[k][-1] == 0 else "limit"),
            "target identity",
        )
    return dict(counts), roots


def validate_config(ref, folder, variant, flow):
    doc = json.loads((folder / "input.json").read_bytes(), object_pairs_hook=unique)
    plan = json.loads((BASE / "plan.json").read_bytes())
    need(doc["version"] == 4 and len(doc["cases"]) == 1, "one flow")
    c = doc["cases"][0]
    names = [flow + s for s in "ABCD"]
    conditions = {
        k: {rid: dict(first_budget_us=t[0], period_us=t[1]) for rid, t in zip(names, vals)}
        for k, vals in plan["objectives"].items()
    }
    meta = dict(
        study=variant,
        id=flow,
        m=2,
        budgets=[4],
        d=2,
        x=0,
        y=0,
        objectives=conditions,
        rules=plan["rules"] if variant == "prob" else ["deadline"],
        policies=plan["policies"] if variant == "prob" else plan["ablation"],
        fixed=plan["fixed"] if variant == "prob" else [],
        models=plan["tariffs"],
    )
    people = c.pop("requests")
    need(stringify(c) == stringify(meta) and len(people) == 4, "frozen controls")
    for name, req, arrival in zip(names, people, [0, 0, 6, 11]):
        paths = req.pop("drafts")
        scores = req.pop("scores")
        need(decode(req.pop("private_target")) == ref[0][name], "normalized target")
        need(
            stringify(req)
            == stringify(
                dict(
                    prompt=plan["prompts"][name],
                    id=name,
                    method="tree",
                    limit=12,
                    depth=2,
                    capacity=4,
                    budget=3,
                    arrival_us=arrival,
                )
            ),
            "request identity",
        )
        need(set(paths) == set(scores) and len(paths) == len(ref[0][name]), "table coverage")
        for key, pool in paths.items():
            prefix = decode(key)
            need((name, tuple(prefix)) in ref[1], "root identity")
            expect = pool_for(ref, name, prefix, variant)
            need(
                len(pool) == len(scores[key]) == len(expect)
                and {tuple(decode(p)) for p in pool} == set(expect)
                and {tuple(decode(p)): q for p, q in scores[key] if type(q) is int} == expect,
                "pool identity",
            )


def trials(variant, flow):
    controls = [("ar_single", None), ("efficiency", 4), ("tree_guard", 4), ("deadline_tree", 4)]
    if variant == "prob":
        controls.extend((name, 4) for name in ("tree_rate", "trim", "root_only"))
    for model in ("fixed", "bucket"):
        for goal in ("equal", "tiered"):
            for selector, budget in controls:
                choices = ["deadline"]
                if variant == "prob":
                    choices += ["fill", "split"]
                    if selector in ("ar_single", "deadline_tree", "efficiency"):
                        choices += ["cap1"]
                for rule in choices:
                    cid = f"{flow}-{model}-{selector}" + ("-B4" if budget else "") + f"#{goal}@{rule}"
                    yield cid, dict(case_id=cid, study=variant, flow=flow, model=model, policy=selector)


def verify(directory, trace):
    ref = reference(trace)
    families = ["prob", "rank"]
    if any(not q for pool in ref[1].values() for q, _ in pool.values()):
        families.append("positive")
    need({p.name for p in directory.iterdir()} == set(families), "variant identity")
    stats = {}
    for variant in families:
        total = Counter()
        visited = set()
        for i in range(1, 9):
            flow = f"S{i:02}"
            folder = directory / variant / flow
            validate_config(ref, folder, variant, flow)
            want = dict(trials(variant, flow))
            with (folder / "raw/events.jsonl").open() as f:
                for k, rows in groupby(map(json.loads, f), lambda e: e["case_id"]):
                    need(k in want, "extra trial")
                    tag = want.pop(k)
                    counts, roots = walk(ref, tag, list(rows))
                    if variant != "prob" and tag["policy"] == "ar_single":
                        total["auxiliary_ar"] += 1
                    else:
                        total["trials"] += 1
                        total.update(counts)
                        visited.update(roots)
            need(not want, "missing trials")
        total["unique_accessed"] = len(visited)
        stats[variant] = dict(total)
    need(stats["prob"]["unique_accessed"] == len(ref[1]), "uncovered roots")
    return stats


if __name__ == "__main__":
    print(
        json.dumps(
            verify(Path(sys.argv[1]), BASE.parents[1] / "results/E012/trace"), indent=2, sort_keys=True
        )
    )
