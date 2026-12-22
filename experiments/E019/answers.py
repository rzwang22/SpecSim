"""Readout diagnostics using production selection on the captured and the original scores."""

from collections import Counter, defaultdict
from experiments.E012.codec import unpack
from experiments.E013.work import E12, CODES, read
from experiments.E014.frozen import public, MemberTime
from experiments.E016.fit import fit
from specsim.staged import best
from specsim.switching import digest
from .collect import corpus


def winner(logical, edges, tokens, codes, curve):
    batch = []
    for (i, n, _), pair in zip(logical, edges, strict=True):
        p = tokens[i][:n]
        batch.append(
            dict(id=i, prefix=p, x=codes[i]["ids"] + p, pool=[[[k], v // 1000] for k, v in pair])
        )
    batch.sort(key=lambda x: x["id"])
    times = [MemberTime(m["id"], j, 0, 1, 1, len(m["prefix"]), True) for j, m in enumerate(batch)]
    return best(public(batch, times, 0, 1994), tuple(len(m["x"]) for m in batch), curve)


def numeric(w, obj):
    codes = {**CODES, **corpus()}
    tokens = {
        r["id"]: r["tokens"] for r in read(E12 / "trace/targets.jsonl.gz") + list(corpus().values())
    }
    frozen = {(i, n): u["edges"] for i, v in corpus().items() for n, u in enumerate(v["draft"])}
    for x in read(E12 / "trace/trees.jsonl.gz"):
        frozen[x["id"], len(x["prefix"])] = sorted(
            next(u["edges"] for u in x["queries"] if not u["branch"]), key=lambda u: u["rank"]
        )
    jobs = defaultdict(list)
    for job in w["jobs"]:
        jobs[job["key"]].append(job)
    mismatch = []
    counts = Counter()
    affected = defaultdict(set)
    unstable = defaultdict(set)
    curve = fit()[0]
    memo = {}
    for rec in sorted(obj["records"], key=lambda x: x["at"]):
        b, j, k, h = (rec[x] for x in ("block", "rep", "name", "answer"))
        key = w["copies"].get(k, k)
        ans = obj["answers"][h]
        unstable[key].add(h)
        if k in w["cal"]:
            counts["cal_range"] += len(ans)
            continue

        def compare(i, name, x, y):
            counts[name] += 1
            if x != y:
                affected[name].update(job["case"] for job in jobs[key])
                mismatch.append([b, j, k, i, name, x, y])

        stage, logical = jobs[key][0]["logical"]
        if stage == "V":
            for (i, n, p), pred in zip(logical, ans, strict=True):
                if len(p) + 1 != len(pred) or any(type(u) != int or not 0 <= u < 50277 for u in pred):
                    raise ValueError(k)
                y = tokens[i]
                compare(i, "root", pred[0], y[n])
                hit = [y[n]] in p and n + 1 < len(y)
                if hit:
                    compare(i, "child", pred[1 + p.index([y[n]])], y[n + 1])
                counts["unvisited"] += len(p) - int(hit)
        else:
            ref = []
            for (i, n, _), pairs in zip(logical, ans["edges"], strict=True):
                ref.append([[x["id"], x["u"]] for x in frozen[i, n]])
                for (u, v), (s, t) in zip(pairs, ref[-1], strict=True):
                    compare(i, "top", u, s)
                    compare(i, "ppm", v, t)
                    compare(i, "q", v // 1000, t // 1000)
            if (key, h) not in memo:
                actual = winner(logical, ans["edges"], tokens, codes, curve)
                if digest(ans) != digest(dict(edges=ans["edges"], winner=actual)):
                    raise ValueError("recorded choice")
                memo[key, h] = winner(logical, ref, tokens, codes, curve)
            for field in ("ids", "N"):
                compare("*", field, ans["winner"][field], memo[key, h][field])
    paths = set().union(*(affected[x] for x in ("ids", "root", "child", "top")))
    pub = paths | affected["q"] | affected["N"]
    total = len(set(q["case"] for q in w["jobs"]))
    return dict(
        counts=dict(counts),
        mismatch=mismatch,
        affected=sorted(pub),
        closed=total - len(pub),
        ppm_closed=total - len(pub | affected["ppm"]),
        path_closed=total - len(paths),
        changes=sorted(paths),
        unstable=sorted(k for k, v in unstable.items() if len(v) > 1),
    )
