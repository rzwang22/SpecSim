"""Independent CPU evidence checker. No calls to wall, tree_rate, Engine or event replay."""

from pathlib import Path
from random import Random
from collections import Counter
from functools import cache
from hashlib import sha256
import json
from experiments.E018.inspection import roots
from experiments.E018.options import options
from experiments.E019.reference import DATA, PLAN, N, A, check, same, pack, digest

from experiments.evidence import read as rows

HERE = Path(__file__).parent
PRE = "6ebe4f9da91bb4140e06670b04a4a9d013527609"
FLOW = DATA.parent / "E020"


@cache
def source():
    w = rows(DATA / "work.gz")[0]
    trace = {x["id"]: x for x in rows(DATA / "trace.gz")}
    return trace, w, roots(w)


def fields(x, names):
    check(type(x) is dict and set(x) == set(names.split()), names)


def span(*t):
    check(all(type(x) is int and x >= 0 for x in t) and list(t) == sorted(t), "clock order")


def work(u, s, e, seq, paths):
    fields(u, "head calls total forward read")
    check(all(type(n) is int and n > 0 for n in u.values()), "integer ns")
    check(u["forward"] + u["read"] <= u["total"] <= e - s and u["calls"] == 1, "inner span")
    check(
        u["head"] == len(seq) * max(len(x) + len(y) for x, y in zip(seq, paths, strict=True)),
        "padded rows",
    )


def layout(seed):
    c, w, answers = source()
    keys = sorted(w["cal"])
    streams = list(N)
    Random(seed).shuffle(streams)
    rng = Random(seed)
    perm = []
    for _ in range(5):
        tmp = keys[:]
        rng.shuffle(tmp)
        perm.append(tmp)
    arm = [A[(seed - 20001 + j) % 3] for j in range(3)]
    return dict(
        seed=seed,
        cal=perm,
        order=[[f, a, r] for f in streams for r in range(2) for a in (arm[::-1] if r else arm)],
    )


def stream(x, identity, den, prev):
    fields(x, "flow arm rep den origin end rounds idle seen admit tokens delivery")
    f, a, r = identity
    same([x["flow"], x["arm"], x["rep"], x["den"]], [f, a, r, den], "flow binding")
    orig = x["origin"]
    span(prev, orig, x["end"])
    check(orig > 0 and x["rounds"], "empty")
    trace, _, _ = source()
    names = [f + c for c in "ABCD"]
    todo = list(zip(names, [0, 0, 6000, 11000]))
    ids = {i: trace[i]["ids"] for i in names}
    y = {i: [] for i in names}
    delivered = {i: [] for i in names}
    admit, seen = {}, {}
    live = [None, None]
    end = orig
    queue = []
    idle = list(reversed(x["idle"]))
    count = Counter()
    bad = []
    jobs = []

    def compare(j, i, k, value, expect):
        count[k] += 1
        if value != expect:
            bad.append([j, i, k, value, expect])

    cost = dict.fromkeys("D1 V select build idle wrapper schedule settle".split(), 0)

    def log(j, k, rec, seq, paths):
        work(rec["ns"], rec["start"], rec["done"], seq, paths)
        key = digest(
            ["pythia-e012-fp32-eager-noKV-layout13-v1", k, [[s, p] for s, p in zip(seq, paths)]]
        )
        ns = rec["ns"]["total"]
        cost[k] += ns
        cost["wrapper"] += rec["done"] - rec["start"] - ns
        jobs.append(
            [
                j,
                k,
                key,
                ns,
                rec["split"] - rec["done"] if k == "D1" else 0,
                rec["selected"] - rec["split"] if k == "D1" else 0,
            ]
        )

    for j, o in enumerate(x["rounds"], 1):
        fields(o, "boundary slots mode scheduled d v out commit end")
        t = o["boundary"]
        if idle and idle[-1][0] <= t:
            left, right = idle.pop()
            span(end, left, right, t)
            check(
                todo
                and live == [None, None]
                and not queue
                and (left - orig) * 5000 < todo[0][1] * den <= (right - orig) * 5000,
                "idle",
            )
            cost["idle"] += right - left
        while todo and (t - orig) * 5000 >= todo[0][1] * den:
            i, _ = todo.pop(0)
            seen[i] = t
            queue.append(i)
        while queue and None in live:
            i = queue.pop(0)
            admit[i] = t
            live[live.index(None)] = i
        same(live, o["slots"], "slots")
        g = [i for i in live if i]
        check(g, "empty batch")
        draft = a == "L" or (a == "IT" and j != 1 and min(len(y[i]) for i in g) < 11)
        check(o["mode"] == ("L" if draft else "A") and (o["d"] is not None) == draft, "action")
        seq = [ids[i] + y[i] for i in g]
        paths = [[] for i in g]
        d, v = o["d"], o["v"]
        ts = [end, t, o["scheduled"]]
        cost["schedule"] += o["scheduled"] - t
        if draft:
            fields(d, "start done split selected edges ns choice")
            ts.extend([d["start"], d["done"], d["split"], d["selected"]])
            log(j, "D1", d, seq, paths)
            cost["build"] += d["split"] - d["done"]
            cost["select"] += d["selected"] - d["split"]
            states = {}
            for i, edges in zip(g, d["edges"], strict=True):
                check(
                    len(edges) == 2
                    and len({z for z, u in edges}) == 2
                    and all(type(z) is type(u) is int and 0 <= z < 50277 for z, u in edges)
                    and 0 <= edges[1][1] <= edges[0][1]
                    and sum(u for z, u in edges) <= 1000000,
                    f"mass round {j} {i}",
                )
                check(
                    edges[0][1] + 50276 * edges[1][1] > 1000000 - 50277,
                    f"mass round {j} {i}",
                )
                history = trace[i]
                if history["tokens"][: len(y[i])] == y[i] and len(y[i]) < len(history["draft"]):
                    gold = sorted(history["draft"][len(y[i])]["edges"], key=lambda e: e["rank"])
                    for (tok, u), m in zip(edges, gold, strict=True):
                        compare(j, i, "id", tok, m["id"])
                        compare(j, i, "ppm", u, m["u"])
                        compare(j, i, "q", u // 1000, m["u"] // 1000)
                states[i] = (
                    pack(y[i]),
                    len(ids[i]) + len(y[i]),
                    {pack(y[i] + [tok]): u // 1000 for tok, u in edges},
                )
            win = options(states, 1994)[0]
            same(d["choice"], win, "decision")
            for i, p in win["ids"]:
                paths[g.index(i)].append([0 if p[-1] == "␃" else ord(p[-1]) - 983040])
        fields(v, "start done paths pred ns")
        span(*ts, v["start"], v["done"], o["commit"], o["end"])
        same(v["paths"], paths, "selected rows")
        log(j, "V", v, seq, paths)
        issued = []
        for i, z, p in zip(g, v["pred"], paths, strict=True):
            check(
                len(z) == 1 + len(p) and all(type(n) is int and 0 <= n < 50277 for n in z),
                "greedy rows",
            )
            visit = [z[0]]
            if [z[0]] in p and z[0] and len(y[i]) < 11:
                visit.append(z[1 + p.index([z[0]])])
            count["unvisited"] += len(z) - len(visit)
            for token in visit:
                k = len(y[i])
                truth = trace[i]["tokens"]
                if k < len(truth) and y[i] == truth[:k]:
                    compare(j, i, "visited", token, truth[k])
                y[i].append(token)
                delivered[i].append(o["commit"])
            if not y[i][-1] or len(y[i]) == 12:
                live[live.index(i)] = None
            issued.append(visit)
        same(o["out"], issued, "greedy")
        end = o["end"]
        cost["settle"] += end - v["done"]
    check(not idle and not todo and not queue and not any(live) and end == x["end"], "censored")
    same(
        [seen, admit, delivered, y], [x[k] for k in ("seen", "admit", "delivery", "tokens")], "observed"
    )
    for i in names:
        compare(0, i, "output", y[i], trace[i]["tokens"])
    cost["T"] = end - orig
    cost["residual"] = cost["T"] - cost["build"] - cost["select"] - cost["V"] - cost["D1"]
    cost["other"] = (
        cost["residual"] - cost["wrapper"] - cost["idle"] - cost["schedule"] - cost["settle"]
    )
    check(min(cost.values()) >= 0, "accounting")
    return dict(cost=cost, jobs=jobs, counts=dict(count), bad=bad)


def check_block(z, b, end):
    fields(z, "seed cal den freeze runs")
    same(b, z["seed"], "seed")
    _, w, ans = source()
    p = layout(b)
    total = {k: [] for k in w["cal"]}
    for item, (j, k) in zip(
        z["cal"], ((j, k) for j, order in enumerate(p["cal"]) for k in order), strict=True
    ):
        name, r, start, last, answer, u = item
        same([k, j, ans[k]], [name, r, answer], "calibration")
        span(end, start, last)
        seq, paths = zip(*w["cal"][k])
        work(u, start, last, seq, paths)
        total[k].append(u["total"])
        end = last
    den = sorted(sorted(a)[2] for a in total.values())[42]
    same(den, z["den"], "den")
    span(end, z["freeze"])
    end = z["freeze"]
    records = []
    for x, tag in zip(z["runs"], p["order"], strict=True):
        try:
            records.append(stream(x, tag, den, end))
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise ValueError(f"{tag}: {exc}") from exc
        end = x["end"]
    return end, records


def snapshot(folder, formal=True):
    check(
        {p.name for p in folder.iterdir()}
        == {"warm.gz", "environment.gz", "20001.gz", "20002.gz", "20003.gz"},
        ("attempts", sorted({p.name for p in folder.iterdir()} ^
                            {"warm.gz", "environment.gz", "20001.gz", "20002.gz", "20003.gz"})),
    )
    (meta,) = rows(folder / "environment.gz")
    fields(meta, "attempt env revision plan")
    plan = HERE / "plan.json"
    doc = json.loads(plan.read_bytes())
    same(meta["plan"], sha256(plan.read_bytes()).hexdigest(), "protocol")
    same(meta["attempt"], 1, "attempt")
    if formal:
        trusted = json.loads((FLOW / "delivery.json").read_bytes())["sha256"]
        for file in folder.iterdir():
            same(sha256(file.read_bytes()).hexdigest(), trusted[f"results/E020/cpu/{file.name}"], file.name)
        same(meta["revision"], PRE, "preregistration")
    for n, h in doc["sha256"].items():
        same(sha256(Path(n).read_bytes()).hexdigest(), h, n)
    same(
        doc,
        dict(
            models=PLAN["models"],
            sha256=doc["sha256"],
            tie=list(A),
            primary=dict(arms=["L", "IT"], tau=0, flows=list(N), choice="IT"),
            blocks=[layout(b) for b in range(20001, 20004)],
            warm=[[f, a] for f in N[:2] for a in A],
        ),
        "plan",
    )
    env = meta["env"]
    versions = dict(
        l.split()[0].split("==")
        for l in Path("experiments/E012/collect.lock").read_text().splitlines()
        if "==" in l
    )
    for k in ("machine", "system", "release"):
        check(type(env[k]) is str and env[k], k)
    same(
        env,
        dict(
            machine=env["machine"],
            system=env["system"],
            release=env["release"],
            python="3.12.13",
            versions=versions,
            clock="perf_counter_ns",
            threads=1,
            interop=1,
            deterministic=True,
            device="cpu",
            dtype="float32",
            kv=False,
            attn="eager",
        ),
        "environment",
    )
    end = 0
    for x, (f, a) in zip(rows(folder / "warm.gz"), doc["warm"], strict=True):
        stream(x, [f, a, -1], 7000000, end)
        end = x["end"]
    for seed in range(20001, 20004):
        try:
            (v,) = rows(folder / f"{seed}.gz")
            end, rec = check_block(v, seed, end)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            raise ValueError(f"{seed}.gz line 1: {exc}") from exc
        yield v, rec
