"""Measurement contract. Check raw windows before aggregation and reconstruct executed paths."""

from pathlib import Path
from statistics import median
import re
from experiments.E013.work import read, sha
from experiments.E020.actual import source, work, stream, fields, span, same, check
from .protocol import checked, FILE
from .route import Router, enter
from .past import jobs
from .metrics import windows
from .mapping import ROOT
from experiments.evidence import decode


def durations(win):
    if type(win) is not list or len(win) != 6:
        raise ValueError("window")
    for j in range(3):
        if j and win[j] is None and win[5 - j] is None:
            continue
        span(win[j], win[5 - j])
    return windows(win)


def ordered(win, prev):
    durations(win)
    for i in range(3):
        if win[i] is not None:
            span(prev[i], win[i])
        else:
            check(prev[i] is None, "clock dropped")
    return win[5:2:-1]


def inside(win, start, end, ns, prev):
    tail = ordered(win, prev)
    span(start, win[0], win[-1], end - ns["read"])
    same(ns["forward"], win[5] - win[0], "forward clock")
    return tail


def run(r, tag, den, prev, router):
    f, a, n = tag
    fields(r, "arm category entry lookups chosen body window forwards keys elapsed")
    choice = enter(a, f, router)
    same([r["arm"], r["category"], r["lookups"], r["chosen"]], [a, f, int(a == "H"), choice], "route")
    x = r["body"]
    win = r["window"]
    end = ordered(win, prev)
    same([win[0], win[-1] - win[0]], [x["origin"], r["elapsed"]], "endpoint")
    t, u = r["entry"]
    span(win[0], t, u, x["rounds"][0]["boundary"], x["end"], end[0])
    record = stream(x, [f, choice, n], den, prev[0])
    same(r["keys"], [list(v[:3]) for v in jobs(x)], "physical key")
    cur = win[:3]
    ns = [o[k] for o in x["rounds"] for k in ("d", "v") if o[k]]
    for obs, j in zip(r["forwards"], ns, strict=True):
        cur = inside(obs, j["start"], j["done"], j["ns"], cur)
    for p, q in zip(cur, end):
        if p is not None:
            span(p, q)
    return end, record


def read_one(path):
    (v,) = read(path)
    return v


def directory(path, expected):
    actual = {u.name for u in path.iterdir()}
    check(expected == actual, ("session coverage", str(path.name), sorted(actual ^ expected)))


def content(folder, formal=False):
    directory(folder, {"s1", "s2"})
    plan = checked()
    if formal:
        trust = decode((ROOT / "acquisition.json").read_text())
        same(
            {str(p.relative_to(folder)): sha(p) for p in folder.glob("*/*")},
            trust["sha256"],
            "snapshot",
        )
    router = Router(plan["mapping"]["two"])
    _, w, ans = source()
    blocks = []
    data = []
    pids = set()
    ref = None
    for s in plan["sessions"]:
        base = folder / ("s" + str(s["session"]))
        meta = read_one(base / "launch.gz")
        env = read_one(base / "env.gz")
        done = read_one(base / "end.gz")
        fields(meta, "session pid start revision tree plan profile")
        fields(done, "attempts end error")
        same(meta["session"], s["session"], "index")
        same(meta["plan"], sha(FILE), "plan")
        for k in ("revision", "tree"):
            check(re.fullmatch("[0-9a-f]{40}", meta[k]), k)
            if formal:
                same(meta[k], trust[k], k)
        check(type(meta["pid"]) is int and meta["pid"] > 0 and meta["pid"] not in pids, "pid")
        pids.add(meta["pid"])
        v = [meta["revision"], meta["tree"], env]
        if ref is not None:
            same(v, ref, "session binding")
        ref = v
        versions = dict(
            l.split()[0].split("==")
            for l in Path("experiments/E012/collect.lock").read_text().splitlines()
            if "==" in l
        )
        same(
            env,
            dict(
                machine=env["machine"],
                system=env["system"],
                release=env["release"],
                versions=versions,
                python="3.12.13",
                clock="perf_counter_ns",
                threads=1,
                interop=1,
                deterministic=True,
                device="cpu",
                dtype="float32",
                kv=False,
                attn="eager",
            ),
            "env",
        )
        fields(meta["profile"], "clocks empty")
        specs = meta["profile"]["clocks"]
        fields(specs, "perf_counter thread_time process_time")
        prev = [
            meta["start"],
            0 if specs["thread_time"] else None,
            0 if specs["process_time"] else None,
        ]
        for key, info in specs.items():
            if key != "perf_counter" and info is None:
                continue
            fields(info, "resolution adjustable monotonic")
            check(info["monotonic"] is True and info["resolution"] > 0, "monotonic")
        check(len(meta["profile"]["empty"]) == 128, "clock profile")
        for win in meta["profile"]["empty"]:
            prev = ordered(win, prev)
        check(
            done["error"] is None and set(done["attempts"]) == {str(p["seed"]) for p in s["blocks"]},
            "interrupted",
        )
        names = {"launch.gz", "end.gz", "env.gz", "warm.gz"}
        for r, (f, a) in zip(read(base / "warm.gz"), s["warm"], strict=True):
            prev, _ = run(r, [f, a, -1], plan["warm_den"], prev, router)
        for p in s["blocks"]:
            b = p["seed"]
            a = done["attempts"][str(b)]
            check(type(a) is int and a in (1, 2), ("attempt", b))
            if a == 2:
                k = f"failed-{b}-1.gz"
                names.add(k)
                failed = read_one(base / k)
                same([failed["error"], failed["attempt"], failed["seed"]], ["OSError", 1, b], "failed")
                check(len(failed["runs"]) < 64 and len(failed["cal"]) <= 425, "retry")
                span(prev[0], failed["stopped"])
                prev[0] = failed["stopped"]
            name = f"{b}.gz"
            names.add(name)
            try:
                z = read_one(base / name)
                fields(z, "seed attempt cal den freeze runs")
                same([b, a], [z["seed"], z["attempt"]], "block")
                cal = {k: [] for k in w["cal"]}
                for u, (j, k) in zip(
                    z["cal"],
                    ((j, k) for j, nameset in enumerate(p["cal"]) for k in nameset),
                    strict=True,
                ):
                    key, rep, start, end, pred, ns, win = u
                    same([key, rep, pred], [k, j, ans[k]], "cal")
                    span(prev[0], start, end)
                    work(ns, start, end, *zip(*w["cal"][k]))
                    prev = inside(win, start, end, ns, prev)
                    prev[0] = end
                    cal[k].append(ns["total"])
                den = median(map(median, cal.values()))
                same(den, z["den"], "den")
                span(prev[0], z["freeze"])
                prev[0] = z["freeze"]
                tag = None
                for tag, r in zip(p["order"], z["runs"], strict=True):
                    prev, rec = run(r, tag, den, prev, router)
                    data.append((b, dict(r["body"], arm=r["arm"]), r["chosen"], rec))
                blocks.append(z)
            except (KeyError, ValueError, IndexError, TypeError, AttributeError) as exc:
                raise ValueError(f"{name} line 1 {locals().get('tag')}: {exc}") from exc
        span(prev[0], done["end"])
        directory(base, names)
    return plan["mapping"], blocks, data
