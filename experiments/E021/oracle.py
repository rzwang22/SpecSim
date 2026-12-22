"""Independent standard-library reference. No route, wall, selection or aggregation imports."""

from pathlib import Path
from hashlib import sha256
from itertools import permutations, zip_longest
from collections import Counter
from random import Random
from functools import cache
import sys, subprocess
from experiments.evidence import read, decode
from experiments.E019.reference import N, A, Cost, derive, describe, compare, PLAN, digest
from experiments.E020.actual import same, check, work, span, fields, source, stream
from experiments.E014.reference import canon

ROOT = Path("results/E021")
CPU = ROOT / "cpu"
PLAN_FILE = Path("experiments/E021/plan.json")
FOUR = A + ("H",)
ORIGINAL = "6ebe4f9da91bb4140e06670b04a4a9d013527609"
FROZEN = "b60a3e736226912a69e281081c9e9aa47ebd4c51"
CAPTURE = "65d7e847d059ab3228121ec1ba3dfa95b3f84fa6"


def git(*args):
    return subprocess.check_output(["git", *args])


def sha(f):
    return sha256(f.read_bytes()).hexdigest()


def one(p):
    (v,) = read(p)
    return v


@cache
def prices():
    src = "results/E020/forecast.tsv"
    data = git("show", ORIGINAL + ":" + src)
    check(data == Path(src).read_bytes(), "price identity")
    labels, *records = data.decode().splitlines()
    check(labels.split("\t") == ["tariff", "block", "flow", *A], "price header")
    tables = {}
    for r in records:
        k, b, f, *cost = r.split("\t")
        table = tables.setdefault(k + "-" + b, {})
        check(f in N and f not in table, "price domain")
        table[f] = dict(zip(A, map(int, cost), strict=True))
    check(len(tables) == 7 and all(set(t) == set(N) for t in tables.values()), "prices")
    return tables


@cache
def mapping():
    p = prices()["P-0"]
    t = [sum(v[k] for v in p.values()) for k in A]
    result = dict(
        version=1,
        predictions=p,
        source=ORIGINAL,
        ticks=t,
        sha256=sha(Path("results/E020/forecast.tsv")),
    )
    for k, arms in (("two", ("L", "IT")), ("three", A)):
        opt = {f: [u for u in arms if all(v[u] <= v[x] for x in arms)] for f, v in p.items()}
        result[k + "_optimal"] = opt
        result[k] = {f: l[0] for f, l in opt.items()}
        t.append(sum(p[f][a] for f, a in result[k].items()))
    result["digest"] = sha256(canon(result["two"])).hexdigest()
    return result


@cache
def schedule(s):
    rng = Random(21000 + s)
    codes = list(("ALIH ALHI AILH IAHL IHAL HAIL", "AIHL AHLI AHIL HALI HLAI HIAL")[s - 1].split())
    rng.shuffle(codes)
    order = list(N)
    rng.shuffle(order)
    counts = Counter()
    blocks = []
    for offset in range(6):
        b = 20995 + 6 * s + offset
        seq = list(N)
        Random(10000 + b).shuffle(seq)
        bit = Random(20000 + b)
        runs = []
        for f in seq:
            arms = codes[(offset + order.index(f)) % 6]
            first = arms[:: (-1 if bit.getrandbits(1) else 1)]
            for n, line in enumerate([first, first[::-1]]):
                for j, ch in enumerate(line):
                    a = "IT" if ch == "I" else ch
                    counts[f, a, j] += 1
                    runs.append([f, a, n])
        cal = []
        seed = Random(30000 + b)
        for _ in range(5):
            keys = sorted(source()[1]["cal"])
            seed.shuffle(keys)
            cal.append(keys)
        blocks.append(dict(seed=b, cal=cal, order=runs))
    check(len(counts) == 128 and set(counts.values()) == {3}, "position balance")
    return dict(session=s, warm=[[f, a] for f in N[:2] for a in FOUR], blocks=blocks)


def protocol(x):
    for f in N:
        observed = [
            tuple(a for g, a, j in b["order"] if f == g and r == j)
            for s in [1, 2]
            for b in schedule(s)["blocks"]
            for r in [0, 1]
        ]
        check(sorted(observed) == sorted(permutations(FOUR)), "all permutations")
    same(
        x,
        dict(
            schema="SpecSim-E021-1",
            sessions=[schedule(1), schedule(2)],
            mapping=mapping(),
            models=PLAN["models"],
            primary=dict(
                arms=["L", "IT"],
                challenger="H",
                fee=0,
                weight="equal",
                estimator="min(mean(L),mean(IT))-mean(H)",
                blocks=12,
                unit="ns",
                required="complete and comparable",
                strict_direction=True,
            ),
            interruption=dict(attempts=2, retry="OSError before block completion"),
            order="wall thread process process thread wall",
            warm_den=7000000,
            sha256={k: sha(Path(k)) for k in x["sha256"]},
        ),
        "protocol",
    )
    same(x, decode(git("show", FROZEN + ":" + str(PLAN_FILE))), "frozen plan")
    same(decode((ROOT / "mapping.json").read_text()), mapping(), "map")


def inventory(done, names, s):
    fields(done, "attempts end error")
    check(done["error"] is None, "incomplete")
    seeds = {str(p["seed"]) for p in schedule(s)["blocks"]}
    check(set(done["attempts"]) == seeds, "attempt inventory")
    required = {"warm.gz", "env.gz", "launch.gz", "end.gz"}
    for b, n in done["attempts"].items():
        check(type(n) is int and 1 <= n <= 2, "attempt order")
        required.add(b + ".gz")
        if n == 2:
            required.add("failed-" + b + "-1.gz")
    check(names == required, ("coverage", sorted(names ^ required)))


def clock(window, prev):
    check(type(window) is list and len(window) == 6, "clock shape")
    out = window[3:][::-1]
    for j, (pre, start, end) in enumerate(zip(prev, window[:3], out, strict=True)):
        if j and pre is None:
            check(start is end is None, "unsupported clock")
        else:
            span(pre, start, end)
    return out


def interval(t):
    w, j, p, q, k, e = t
    a = e - w
    b = k - j if j is not None else None
    c = q - p if p is not None else None
    return [
        a,
        b,
        c,
        a - b if b is not None else None,
        c - b if b is not None and c is not None else None,
    ]


def network(t, prev, start, end, ns):
    last = clock(t, prev)
    span(start, t[0], t[5], end - ns["read"])
    same(t[5] - t[0], ns["forward"], "forward")
    return last


def run(r, f, a, n, den, prev):
    fields(r, "body arm chosen category entry window lookups forwards keys elapsed")
    x = r["body"]
    pick = mapping()["two"][f] if a == "H" else a
    same(
        [a, f, pick, 1 if a == "H" else 0],
        [r[k] for k in ("arm", "category", "chosen", "lookups")],
        "locked",
    )
    end = clock(r["window"], prev)
    begin = r["window"][:3]
    same([x["origin"], r["elapsed"]], [begin[0], end[0] - begin[0]], "span")
    left, right = r["entry"]
    span(begin[0], left, right, x["rounds"][0]["boundary"], x["end"], end[0])
    rec = stream(x, [f, pick, n], den, prev[0])
    same([k[:3] for k in rec["jobs"]], r["keys"], "inputs")
    by = [item[k] for item in x["rounds"] for k in ("d", "v") if item[k] is not None]
    for u, j in zip(r["forwards"], by, strict=True):
        begin = network(u, begin, j["start"], j["done"], j["ns"])
    for h, v in zip(begin, end):
        if h is not None:
            span(h, v)
    c = rec["cost"]
    c.update(T=end[0] - x["origin"], entry=right - left)
    c["residual"] = c["T"] - sum(c[k] for k in ("D1", "V", "build", "select", "entry"))
    c["other"] = c["residual"] - sum(c[k] for k in ("idle", "schedule", "wrapper", "settle"))
    check(min(c.values()) >= 0, "accounting")
    return end, rec


def block(z, b, prev=(0, 0, 0), attempt=1):
    p = schedule(1 + int(b >= 21007))["blocks"][(b - 21001) % 6]
    fields(z, "attempt cal den seed freeze runs")
    same([z["attempt"], z["seed"]], [attempt, b], "block id")
    _, wd, answers = source()
    total = {k: [] for k in wd["cal"]}
    for (idx, k), item in zip(
        ((r, k) for r, keys in enumerate(p["cal"]) for k in keys), z["cal"], strict=True
    ):
        name, rep, s, e, pred, ns, t = item
        same([k, idx, answers[k]], [name, rep, pred], "calibration identity")
        span(prev[0], s, e)
        work(ns, s, e, *zip(*wd["cal"][k]))
        prev = network(t, prev, s, e, ns)
        prev[0] = e
        total[k].append(ns["total"])
    den = sorted(sorted(v)[2] for v in total.values())[42]
    same(z["den"], den, "calibration")
    span(prev[0], z["freeze"])
    prev[0] = z["freeze"]
    records = []
    for seq, r in zip(p["order"], z["runs"], strict=True):
        try:
            prev, rec = run(r, *seq, den, prev)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ValueError((b, seq, str(exc))) from exc
        records.append(rec)
    return prev, records


@cache
def raw():
    protocol(decode(PLAN_FILE.read_text()))
    item = ROOT / "acquisition.json"
    cert = decode(item.read_text())
    check(item.read_bytes() == git("show", CAPTURE + ":" + str(item)), "receipt")
    check({p.name for p in CPU.iterdir()} == {"s1", "s2"}, "sessions")
    same(
        cert,
        dict(
            revision=FROZEN,
            tree=git("rev-parse", FROZEN + "^{tree}").decode().strip(),
            sha256={str(p.relative_to(CPU)): sha(p) for p in CPU.glob("*/*")},
        ),
        "trusted archive",
    )
    seen = set()
    results = []
    env = None
    for s in [1, 2]:
        folder = CPU / f"s{s}"
        meta = one(folder / "launch.gz")
        done = one(folder / "end.gz")
        inventory(done, {p.name for p in folder.iterdir()}, s)
        fields(meta, "session pid start revision tree plan profile")
        same(
            [meta[k] for k in ("revision", "tree", "plan", "session")],
            [FROZEN, cert["tree"], sha(PLAN_FILE), s],
            "metadata",
        )
        check(type(meta["pid"]) is int and meta["pid"] > 0 and meta["pid"] not in seen, "pid")
        seen.add(meta["pid"])
        actual = one(folder / "env.gz")
        if not env:
            lock = Path("experiments/E012/collect.lock").read_text().splitlines()
            env = dict(
                machine=actual["machine"],
                system=actual["system"],
                release=actual["release"],
                versions=dict(l.split()[0].split("==") for l in lock if "==" in l),
                python="3.12.13",
                threads=1,
                interop=1,
                deterministic=True,
                device="cpu",
                attn="eager",
                kv=False,
                dtype="float32",
                clock="perf_counter_ns",
            )
        same(actual, env, "environment")
        profile = meta["profile"]
        fields(profile, "clocks empty")
        fields(profile["clocks"], "perf_counter thread_time process_time")
        prev = []
        for j, key in enumerate(["perf_counter", "thread_time", "process_time"]):
            info = profile["clocks"][key]
            if j and info is None:
                prev.append(None)
                continue
            fields(info, "resolution adjustable monotonic")
            check(
                info["resolution"] > 0
                and info["monotonic"] is True
                and type(info["adjustable"]) is bool,
                "clock metadata",
            )
            prev.append(0 if j else meta["start"])
        check(len(profile["empty"]) == 128, "empty")
        for t in profile["empty"]:
            prev = clock(t, prev)
        for r, (f, a) in zip(read(folder / "warm.gz"), schedule(s)["warm"], strict=True):
            prev, _ = run(r, f, a, -1, 7000000, prev)
        for p in schedule(s)["blocks"]:
            b = p["seed"]
            n = done["attempts"][str(b)]
            if n > 1:
                fail = one(folder / f"failed-{b}-1.gz")
                same([fail["attempt"], fail["seed"], fail["error"]], [1, b, "OSError"], "failure")
                check(len(fail["runs"]) < 64 and len(fail["cal"]) <= 425, "partial")
                span(prev[0], fail["stopped"])
                prev[0] = fail["stopped"]
            r = one(folder / f"{b}.gz")
            prev, records = block(r, b, prev, n)
            results.append((r, records))
        span(prev[0], done["end"])
    return results


@cache
def scenario(f, a, case):
    rate = Cost(f, 0, 0, "R", None)
    x, _, events = derive(("4902", f, "equal", a), case, switch=rate)
    return describe(x, events, rate, "orig")


def simulated(src):
    index = read(src / "simulation.gz")
    names = [f + "-" + a for f in N for a in FOUR]
    same([item[0] for item in index], names, "cases")
    check({f.stem for f in (src / "raw").iterdir()} == set(names), "coverage")
    jobs = events = 0
    for case, record in index:
        f, a = case.split("-")
        pick = mapping()["two"][f] if a == "H" else a
        stats, expect = scenario(f, pick, case)
        file = src / "raw" / (case + ".gz")
        r = one(file)
        compare(case, r, expect)
        keys = [
            [e[k] for k in ("stage", "physical_key", "t_us", "duration_us")]
            for e in expect["events"]
            if e["event"] == "start"
        ]
        events += len(expect["events"])
        jobs += len(keys)
        stamp = dict(arm=a, category=f, chosen=pick, lookups=int(a == "H"), fee=0)
        same(
            record,
            [
                stamp,
                stats,
                keys,
                len(expect["events"]),
                len(keys),
                digest(expect["registrations"]),
                sha(file),
            ],
            case,
        )
    print("reference", len(index), events, jobs)


def diagnosis():
    counts = dict.fromkeys(["ppm", "id", "q", "key", "visited", "selection", "output"], 0)
    first = {}
    flows = {}
    unvisited = 0
    for z, rs in raw():
        for r, record in zip(z["runs"], rs):
            x = r["body"]
            f = x["flow"]
            pos = [z["seed"], f, r["arm"], x["rep"]]

            def mark(tag, j, i, v, g):
                if v == g:
                    return
                loc = pos + [j, i, tag, v, g]
                counts[tag] += 1
                first.setdefault(tag, loc)
                flows.setdefault("/".join(map(str, pos)), {}).setdefault(tag, loc)

            unvisited += record["counts"]["unvisited"]
            for j, i, tag, v, g in record["bad"]:
                mark(tag, j, i, v, g)
            ev = scenario(f, r["chosen"], f + "-" + r["chosen"])[1]["events"]
            paths = {o["step"]: o["winner"]["ids"] for o in ev if o["event"] == "select"}
            for j, step in enumerate(x["rounds"], 1):
                mark(
                    "selection",
                    j,
                    None,
                    step["d"]["choice"]["ids"] if step["d"] else None,
                    paths.get(j),
                )
            keys = [[o["step"], o["stage"], o["physical_key"]] for o in ev if o["event"] == "start"]
            for v, g in zip_longest(r["keys"], keys):
                mark("key", (v or g)[0], None, v, g)
    return dict(
        status="incomparable" if counts["output"] + counts["visited"] else "comparable",
        counts=counts,
        first=next(iter(first.values()), None),
        first_by_kind=first,
        by_flow=flows,
        first_output=first.get("visited", first.get("output")),
        differences=sum(counts.values()),
        unvisited=unvisited,
        path_changed=bool(counts["key"] + counts["selection"]),
    )
