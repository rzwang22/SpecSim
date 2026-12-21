"""Independent integer checks of the recorded readouts. No hardware or simulation imports."""

from collections import Counter, defaultdict
from experiments.E014.reference import rows, RESULT, pack, check, same
from experiments.E016.reference import Y, pick, digest
from .legacy import ids, CODES
from .options import options


def examine(w, data):
    env = data["env"]
    check(
        set(env)
        == set("machine platform python device attention cache threads interop torch dtype".split()),
        "env",
    )
    for k, v in dict(
        device="cpu",
        attention="eager",
        cache=False,
        threads=1,
        interop=1,
        dtype="torch.float32",
        torch="2.7.1",
        python="3.12.13",
    ).items():
        same(env[k], v, k)
    frozen = {}
    for r in rows(RESULT / "E012/trace/trees.jsonl.gz"):
        edges = next(q["edges"] for q in r["queries"] if not q["branch"])
        frozen[r["id"], len(r["prefix"])] = [
            [x["id"], x["u"]] for x in sorted(edges, key=lambda x: x["rank"])
        ]
    jobs = defaultdict(list)
    for x in w["jobs"]:
        jobs[x["key"]].append(x)
    counts = Counter()
    mismatches = []
    affected = set()
    paths_changed = set()
    ppm = set()
    variants = defaultdict(set)
    for row in sorted(data["records"], key=lambda r: r["at"]):
        key = row["name"]
        ref = w["copies"].get(key, key)
        h = row["answer"]
        a = data["answers"][h]
        same(digest(a), h, ("answer hash", key))
        variants[ref].add(h)
        tag = [row["block"], row["rep"], key]

        def compare(i, k, x, y):
            counts[k] += 1
            if x != y:
                mismatches.append([*tag, i, k, x, y])
                ppm.update(j["case"] for j in jobs[ref])
                if k in {"ids", "child", "root", "top"}:
                    paths_changed.update(j["case"] for j in jobs[ref])
                if k != "ppm":
                    affected.update(j["case"] for j in jobs[ref])

        def token(x):
            check(type(x) is int and 0 <= x < 50277, (tag, x))

        if ref in w["cal"]:
            for (x, p), pred in zip(w["cal"][ref], a, strict=True):
                check(len(pred) == 1 + len(p), "cal rows")
                for z in pred:
                    token(z)
                counts["cal_range"] += len(pred)
            continue
        s, members = jobs[ref][0]["logical"]
        if s == "D1":
            check(set(a) == {"edges", "winner"}, tag)
            for (i, n, _), pairs in zip(members, a["edges"], strict=True):
                check(len(set(z for z, v in pairs)) == 2 and sum(v for z, v in pairs) <= 1000000, tag)
                for (z, v), (t, u) in zip(pairs, frozen[i, n], strict=True):
                    token(z)
                    check(type(v) is int and v >= 0, tag)
                    compare(i, "top", z, t)
                    compare(i, "ppm", v, u)
                    compare(i, "q", v // 1000, u // 1000)
            winner = pick(
                tuple(sorted((i, n) for i, n, _ in members)), "L", "4902", jobs[ref][0]["pred"]
            )
            states = {
                i: (
                    Y[i][:n],
                    len(CODES[i]["ids"]) + n,
                    {Y[i][:n] + pack([t]): v // 1000 for t, v in pairs},
                )
                for (i, n, _), pairs in zip(members, a["edges"], strict=True)
            }
            same(options(states, jobs[ref][0]["pred"])[0], a["winner"], (tag, "real selection"))
            compare("*", "ids", a["winner"]["ids"], winner["ids"])
            compare("*", "N", a["winner"]["N"], winner["N"])
        else:
            for (i, n, paths), pred in zip(members, a, strict=True):
                check(len(pred) == len(paths) + 1, (tag, i))
                for z in pred:
                    token(z)
                goal = ids(Y[i])
                compare(i, "root", pred[0], goal[n])
                other = [goal[n]] in paths and n + 1 < len(goal)
                if other:
                    compare(i, "child", pred[1 + paths.index([goal[n]])], goal[n + 1])
                counts["unvisited"] += len(paths) - int(other)
    return dict(
        counts=dict(counts),
        mismatch=mismatches,
        affected=sorted(affected),
        closed=16 - len(affected),
        ppm_closed=16 - len(ppm),
        path_closed=16 - len(paths_changed),
        changes=sorted(paths_changed),
        unstable=sorted(k for k, v in variants.items() if len(v) > 1),
    )
