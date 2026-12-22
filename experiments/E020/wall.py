"""External, continuous CPU execution. No targets, forecast paths or recorded durations in flow()."""

import os, sys, platform, subprocess, json
from pathlib import Path
from time import perf_counter_ns
from statistics import median
from importlib.metadata import version
from experiments.E012.codec import unpack
from experiments.E013.backend import descend
from experiments.E013.work import save, read, sha
from experiments.E014.frozen import public, MemberTime
from experiments.E016.fit import fit
from specsim.switch_rules import decide, View
from specsim.staged import best
from .plan import check, HERE, OLD, PLAN

ARR = (0, 0, 6000, 11000)


def due(elapsed, den, tick):
    return elapsed * 5000 >= tick * den


def flow(f, arm, rep, den, ids, call, clock=perf_counter_ns):
    curve = fit()[0]
    names = [f + c for c in "ABCD"]
    y = {i: [] for i in names}
    delivery = {i: [] for i in names}
    seen, admit = {}, {}
    slots = [None, None]
    rounds, idle, queue = [], [], []
    cursor = 0
    origin = clock()
    while True:
        at = clock()
        while cursor < len(names) and due(at - origin, den, ARR[cursor]):
            i = names[cursor]
            seen[i] = at
            queue.append(i)
            cursor += 1
        for j, i in enumerate(slots):
            if i is None and queue:
                slots[j] = queue.pop(0)
                admit[slots[j]] = at
        group = [i for i in slots if i]
        if not group:
            while not due(clock() - origin, den, ARR[cursor]):
                pass
            idle.append([at, clock()])
            continue
        mode = decide(
            arm, View(not rounds, tuple(len(y[i]) for i in group), tuple(12 - len(y[i]) for i in group))
        )
        xs = [ids[i] + y[i] for i in group]
        stamp = dict(boundary=at, slots=slots.copy(), mode=mode)
        d = None
        paths = [[] for i in group]
        scheduled = clock()
        if mode == "L":
            ds = clock()
            raw, dt = call("D1", xs)
            de = clock()
            members = sorted(
                [
                    dict(id=i, x=x, prefix=y[i], pool=[[[tok], v // 1000] for tok, v in edges])
                    for i, x, edges in zip(group, xs, raw, strict=True)
                ],
                key=lambda m: m["id"],
            )
            clocks = [
                MemberTime(m["id"], j, 0, 1, 1, len(m["prefix"]), True) for j, m in enumerate(members)
            ]
            view = public(members, clocks, 0, 1994)
            h = tuple(len(m["x"]) for m in members)
            split = clock()
            choice = best(view, h, curve)
            selected = clock()
            paths = [[unpack(p[len(y[i]) :]) for rid, p in choice["ids"] if rid == i] for i in group]
            d = dict(start=ds, done=de, edges=raw, ns=dt, split=split, selected=selected, choice=choice)
        batch = [dict(x=x, paths=p) for x, p in zip(xs, paths, strict=True)]
        vs = clock()
        pred, vt = call("V", batch)
        ve = clock()
        out = [descend(p, z, 12 - len(y[i]))[0] for i, p, z in zip(group, paths, pred, strict=True)]
        for i, tokens in zip(group, out, strict=True):
            y[i].extend(tokens)
            if len(y[i]) == 12 or y[i][-1] == 0:
                slots[slots.index(i)] = None
        commit = clock()
        for i, tokens in zip(group, out, strict=True):
            delivery[i].extend([commit] * len(tokens))
        stamp.update(
            scheduled=scheduled,
            d=d,
            v=dict(start=vs, done=ve, ns=vt, pred=pred, paths=paths),
            out=out,
            commit=commit,
        )
        rounds.append(stamp)
        done = cursor == 4 and not queue and not any(slots)
        end = clock()
        stamp["end"] = end
        if done:
            break
    return dict(
        flow=f,
        arm=arm,
        rep=rep,
        den=den,
        origin=origin,
        end=end,
        rounds=rounds,
        idle=idle,
        seen=seen,
        admit=admit,
        tokens=y,
        delivery=delivery,
    )


def parts(x):
    start = x["origin"]
    prev = start
    p = dict(T=x["end"] - start, D1=0, V=0, build=0, select=0, schedule=0, settle=0, wrapper=0, idle=0)
    for r in x["rounds"]:
        d, v = r["d"], r["v"]
        ts = [prev, r["boundary"], r["scheduled"]]
        p["schedule"] += ts[2] - ts[1]
        if d:
            ts.extend([d["start"], d["done"], d["split"], d["selected"]])
            p["build"] += d["split"] - d["done"]
            p["select"] += d["selected"] - d["split"]
        ts.extend([v["start"], v["done"], r["commit"], r["end"]])
        if sorted(ts) != ts:
            raise ValueError("overlap")
        for k, j in (("D1", d), ("V", v)):
            if not j:
                continue
            u = j["ns"]
            if (
                not 0 < u["forward"] + u["read"] <= u["total"] <= j["done"] - j["start"]
                or u["calls"] != 1
            ):
                raise ValueError("inner clock")
            p[k] += u["total"]
            p["wrapper"] += j["done"] - j["start"] - u["total"]
        p["settle"] += r["end"] - v["done"]
        prev = r["end"]
    if prev != x["end"] or not x["rounds"]:
        raise ValueError("endpoint")
    p["idle"] = sum(t - s for s, t in x["idle"])
    p["residual"] = p["T"] - sum(p[k] for k in ("D1", "V", "build", "select"))
    p["other"] = p["residual"] - sum(p[k] for k in ("idle", "wrapper", "schedule", "settle"))
    if min(p.values()) < 0:
        raise ValueError("negative accounting")
    return p


def setup():
    from experiments.E012 import capture
    from tokenizers import Tokenizer
    from experiments.E013 import backend

    torch, d, v = backend.load()
    dirs = capture.files(
        Path(os.getenv("SPECSIM_MODEL_CACHE", str(Path.home() / ".cache/specsim-e012")))
    )
    ids = {r["id"]: r["ids"] for r in read(OLD / "trace.gz")}
    if capture.PLAN["models"] != PLAN["models"] or set(ids) != set(PLAN["prompts"]):
        raise ValueError("model")
    for root in dirs.values():
        enc = Tokenizer.from_file(str(root / "tokenizer.json"))
        for i, p in PLAN["prompts"].items():
            if (
                enc.encode(p, add_special_tokens=False).ids != ids[i]
                or enc.decode(ids[i], skip_special_tokens=False) != p
            ):
                raise ValueError(i)
    versions = {}
    for line in Path("experiments/E012/collect.lock").read_text().splitlines():
        if "==" not in line:
            continue
        k, ver = line.split()[0].split("==")
        versions[k] = version(k)
        if versions[k] != ver:
            raise ValueError(k)
    env = dict(
        machine=platform.machine(),
        system=platform.system(),
        release=platform.release(),
        python=platform.python_version(),
        versions=versions,
        threads=torch.get_num_threads(),
        interop=torch.get_num_interop_threads(),
        deterministic=torch.are_deterministic_algorithms_enabled(),
        clock="perf_counter_ns",
        dtype="float32",
        device="cpu",
        attn="eager",
        kv=False,
    )
    if (
        env["python"] != "3.12.13"
        or (env["threads"], env["interop"]) != (1, 1)
        or not env["deterministic"]
    ):
        raise ValueError("runtime")
    calls = []
    for k, m in (("D1", d), ("V", v)):
        if (
            m.training
            or m.device.type != "cpu"
            or m.dtype != torch.float32
            or m.config._attn_implementation != "eager"
        ):
            raise ValueError(k)
        m.register_forward_hook(lambda *_, stage=k: calls.append(stage))

    def call(k, rows):
        calls.clear()
        a, n = backend.stage(d, rows, 2) if k == "D1" else backend.verify(v, rows)
        if calls != [k] or not torch.is_inference_mode_enabled():
            raise ValueError("forward")
        n["calls"] = len(calls)
        return a, n

    return torch, call, ids, env


def run(folder):
    plan = check()
    folder.mkdir(parents=True)
    torch, call, ids, env = setup()
    meta = dict(
        env=env,
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        plan=sha(HERE / "plan.json"),
        attempt=1,
    )
    batch = {
        k: [dict(x=x, paths=p) for x, p in rows] for k, rows in read(OLD / "work.gz")[0]["cal"].items()
    }
    with torch.inference_mode():
        save(folder / "environment.gz", [meta])
        warm = [flow(f, a, -1, 7000000, ids, call) for f, a in plan["warm"]]
        save(folder / "warm.gz", warm)
        for block in plan["blocks"]:
            b = block["seed"]
            cal, records = [], []
            try:
                for rep, names in enumerate(block["cal"]):
                    for name in names:
                        start = perf_counter_ns()
                        ans, ns = call("V", batch[name])
                        cal.append([name, rep, start, perf_counter_ns(), ans, ns])
                den = median(median(u[-1]["total"] for u in cal if u[0] == key) for key in batch)
                freeze = perf_counter_ns()
                for f, a, r in block["order"]:
                    records.append(flow(f, a, r, den, ids, call))
                save(folder / f"{b}.gz", [dict(seed=b, cal=cal, den=den, freeze=freeze, runs=records)])
                print("completed", b, len(records), flush=True)
            except BaseException:
                save(folder / f"partial-{b}.gz", [dict(cal=cal, runs=records)])
                raise


if __name__ == "__main__":
    run(Path(sys.argv[1]))
