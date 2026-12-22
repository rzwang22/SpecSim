"""Input-addressed, paired CPU snapshot. No network or model imports at replay time."""

import sys, platform
from pathlib import Path
from statistics import median
from fractions import Fraction
from time import perf_counter_ns as clock
from collections import defaultdict
from experiments.E013.work import read, save
from specsim.switching import digest
from .freeze import DATA
from .legacy import timing, check, same


def work():
    return read(DATA / "work.gz")[0]


def inputs(w, name):
    if name in w["cal"]:
        return "V", w["cal"][name]
    _, s, rows = w["keys"][w["copies"].get(name, name)]
    return s, rows


def run(target):
    if target.exists():
        raise FileExistsError(target)
    from experiments.E013 import backend as b
    from experiments.E014.frozen import public, MemberTime
    from experiments.E016.fit import fit
    from specsim.staged import best

    w = work()
    torch, d, v = b.load()
    curve = fit()[0]
    env = dict(
        python=platform.python_version(),
        machine=platform.machine(),
        platform=platform.platform(),
        torch=str(torch.__version__),
        dtype=str(d.dtype),
        device=str(d.device),
        attention=d.config._attn_implementation,
        cache=False,
        threads=torch.get_num_threads(),
        interop=torch.get_num_interop_threads(),
    )
    print(env, flush=True)
    jobs = {z["key"]: z for z in w["jobs"]}
    calls = []
    answers = {}
    records = []
    handles = [model.register_forward_hook(lambda *_: calls.append(1)) for model in (d, v)]
    batch = {name: [dict(x=x, paths=p) for x, p in inputs(w, name)[1]] for name in w["order"][0][2]}

    def invoke(name):
        k = w["copies"].get(name, name)
        s, rows = inputs(w, name)
        calls.clear()
        if s == "V":
            answer, info = b.verify(v, batch[name])
        else:
            raw, info = b.stage(d, [x for x, _ in rows], 2)
            t = clock()
            members = sorted(
                [
                    dict(id=i, x=x, prefix=x[len(x) - n :], pool=[[[z], u // 1000] for z, u in edges])
                    for (i, n, _), (x, _), edges in zip(jobs[k]["logical"][1], rows, raw, strict=True)
                ],
                key=lambda m: m["id"],
            )
            clocks = [
                MemberTime(m["id"], j, 0, 1, 1, len(m["prefix"]), True) for j, m in enumerate(members)
            ]
            view = public(members, clocks, 0, jobs[k]["pred"])
            h = tuple(len(m["x"]) for m in members)
            split = clock()
            choice = best(view, h, curve)
            info.update(build=split - t, select=clock() - split)
            answer = dict(edges=raw, winner=choice)
        info["calls"] = len(calls)
        return answer, info

    with torch.inference_mode():
        for _ in range(w["protocol"]["warm"]):
            for name in sorted(batch):
                _, ns = invoke(name)
                check(ns["calls"] == 1, "warm hook")
        start = clock()
        for block, rep, names in w["order"]:
            for name in names:
                at = clock() - start
                ans, ns = invoke(name)
                key = digest(ans)
                answers[key] = ans
                records.append(dict(block=block, rep=rep, name=name, at=at, ns=ns, answer=key))
            print(block, rep, len(records), (clock() - start) / 1e9, flush=True)
    for h in handles:
        h.remove()
    save(target, [dict(work=digest(w), env=env, answers=answers, records=records)])


if __name__ == "__main__" and sys.argv[1] == "run":
    run(Path(sys.argv[2]))


def fixture():
    w = work()
    records = []
    for b, j, names in w["order"]:
        for k in names:
            s, rows = inputs(w, k)
            head = len(rows) * max(len(x) + len(p) for x, p in rows)
            ns = dict(calls=1, total=101 + j, read=1, forward=90, head=head)
            if s == "D1":
                ns.update(build=1, select=1)
            records.append(
                dict(block=b, rep=j, name=k, ns=ns, at=1 + len(records) * 200, answer=digest([]))
            )
    return dict(work=digest(w), env="synthetic", answers={digest([]): []}, records=records)


def round_price(ns, den):
    return max(1, (ns * 10000 + den) // (2 * den))


def prices(data):
    w = work()
    same(digest(w), data["work"], "pre-collection identity")
    for h, a in data["answers"].items():
        same(digest(a), h, "answer")
    costs = defaultdict(lambda: defaultdict(list))
    records = sorted(data["records"], key=lambda a: a["at"])
    t = 0
    used = set()
    if data["env"] != "synthetic":
        from experiments.E013.work import CODES, E12

        targets = read(E12 / "trace/targets.jsonl.gz")
        gold = {
            tuple(CODES[v["id"]]["ids"] + v["tokens"][:n]): token
            for v in targets
            for n, token in enumerate(v["tokens"])
        }
    schedule = ((b, j, k) for b, j, names in w["order"] for k in names)
    for rec, (b, j, k) in zip(records, schedule, strict=True):
        at = rec["at"]
        h = rec["answer"]
        check(type(at) is int and at >= t and h in data["answers"], (k, j, "interval/answer"))
        used.add(h)
        ns = rec["ns"]
        same(rec, dict(block=b, rep=j, name=k, ns=ns, at=at, answer=h), (k, j, "sample"))
        stage, rows = inputs(w, k)
        timing(ns, len(rows) * max(len(x) + len(p) for x, p in rows), stage, (b, j, k))
        if k in w["cal"] and data["env"] != "synthetic":
            same(data["answers"][h], [[gold[tuple(x)]] for x, p in rows], (b, j, k, "root"))
        t = at + ns["total"] + (ns["build"] + ns["select"] if stage == "D1" else 0)
        costs[b][k].append(ns["total"])
    check(used == data["answers"].keys(), "unused")
    out = {}
    for b, raw in costs.items():
        med = {k: median(x) for k, x in raw.items()}
        den = median(med[k] for k in w["cal"])
        noise = {
            k: [x - y for x, y in zip(raw[k], raw[t], strict=True)] for k, t in w["copies"].items()
        }
        absolute = [abs(x) for diffs in noise.values() for x in diffs]
        out[b] = dict(
            den=den,
            median=med,
            mad={k: median(abs(t - med[k]) for t in z) for k, z in raw.items()},
            exact={k: str(Fraction(med[k] * 5000, den)) for k in w["keys"]},
            ticks={k: round_price(med[k], den) for k in w["keys"]},
            noise=noise,
            abs_median=median(absolute),
            peak=max(absolute),
        )
    return out
