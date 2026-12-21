"""Recompute real stages. The clock covers tensor creation to a usable integer result."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
import json, platform, subprocess, sys, time, os
from .work import BASE, DATA, read, save, dump, sha, canonical
from . import backend as b

PLAN = json.loads((BASE / "plan.json").read_bytes())
V_COLS = ["total", "forward", "read", "calls", "head"]
D_COLS = ["total", "post"] + [s + "_" + k for s in ("d1", "d2") for k in V_COLS]
P = DATA / "work.jsonl.gz"


def shape(stage, batch):
    lengths = [len(m["x"]) for m in batch]
    depths = [[len(p) for p in m["paths"]] for m in batch]
    v = stage == "V"
    m = len(batch)
    actual = [h + len(d) for h, d in zip(lengths, depths)] if v else lengths
    S = max(actual)
    detail = dict(m=m, H=lengths, S=S, head=m * S, pad=m * S - sum(actual))
    if v:
        detail.update(depths=depths, L=m + sum(map(len, depths)))
    else:
        ext = [sum(len(p) == 1 and p[0] != 0 and len(m["prefix"]) < 11 for p, q in m["pool"]) for m in batch]
        seq = [h + 1 for h, n in zip(lengths, ext) for _ in range(n)]
        detail.update(
            expand=ext,
            branch_lengths=seq,
            d2_head=len(seq) * max(seq, default=0),
            d2_pad=len(seq) * max(seq, default=0) - sum(seq),
        )
    return detail


def partition(flow):
    return "train" if flow in PLAN["train"] else "hold"


def mapping():
    keys, links = {}, {}
    for r in read(P):
        for stage in ("D", "V"):
            if stage == "D" and r["policy"] == "ar_single":
                continue
            spec = shape(stage, r["members"])
            key = (
                partition(r["flow"])
                + "/"
                + stage
                + "/"
                + sha256(canonical(spec).encode()).hexdigest()[:16]
            )
            links[(r["case"], r["step"], stage)] = key
            keys.setdefault(key, r)
            assert shape(stage, keys[key]["members"]) == spec
    return keys, links


def quartiles(values):
    a = sorted(values)

    def q(p):
        lo, w = divmod((len(a) - 1) * p, 100)
        if not w:
            return a[lo]
        return (a[lo] * (100 - w) + a[lo + 1] * w) / 100

    return [q(i) for i in (25, 50, 75, 95)]


def mechanisms():
    base = [510, 3904, 275, 1340, 403, 337, 13, 577]

    def make(h, paths):
        return dict(x=(base * 2)[:h], paths=paths)

    for name, ms in dict(
        chain=[make(8, [[31], [31, 17]])],
        siblings=[make(8, [[31], [17]])],
        single=[make(8, [[31]])],
        dual=[make(8, []), make(8, [])],
        long=[make(16, []), make(16, [])],
        paid_root=[make(8, []), make(8, [])],
    ).items():
        yield "probe/V/" + name, dict(case=name, step=1, members=ms)


def samples(keys, seed):
    rng = Random(seed)
    for i in range(PLAN["repeats"]):
        order = sorted(keys)
        rng.shuffle(order)
        yield from order


def physical(batch, stage):
    return [
        dict(x=m["x"], paths=m["paths"]) if stage == "V" else dict(x=m["x"], prefix=m["prefix"])
        for m in batch
    ]


def prepared(work):
    for t in work:
        if t["policy"] != "ar_single":
            yield ("D", physical(t["members"], "D"))
        yield ("V", physical(t["members"], "V"))


def usage():
    if sys.platform != "darwin":
        return {}
    data = subprocess.check_output(["pmset", "-g", "batt"], text=True).splitlines()
    power = subprocess.check_output(["pmset", "-g"], text=True)
    return dict(power=data[0], mode=[s.strip() for s in power.splitlines() if "lowpowermode" in s])


def run(out):
    import transformers, safetensors, tokenizers

    out.mkdir()
    torch, d, v = b.load()
    keys, links = mapping()
    keys.update(mechanisms())
    inputs = {}
    manifest = {}
    for k, r in keys.items():
        stage = k.split("/")[1]
        inputs[k] = (stage, physical(r["members"], stage))
        manifest[k] = dict(case=r["case"], step=r["step"], shape=shape(stage, r["members"]))
    save(out / "keys.gz", sorted(manifest.items()))
    save(out / "links.gz", [list(k) + [v] for k, v in sorted(links.items())])
    calls = Counter()

    def hook(name):
        def count(*_):
            calls[name] += 1

        return count

    handles = [d.register_forward_hook(hook("D")), v.register_forward_hook(hook("V"))]

    def operate(stage, data):
        return b.draft(d, data) if stage == "D" else b.verify(v, data)

    def measure(key):
        stage, batch = inputs[key]
        spec = manifest[key]["shape"]
        start = calls[stage]
        answer, t = operate(stage, batch)
        count = calls[stage] - start
        if stage == "V":
            assert count == 1 and sum(map(len, answer)) == spec["L"] and spec["head"] == t["head"]
            return [t[k] for k in V_COLS]
        assert count == 1 + bool(spec["branch_lengths"]) and t["branches"] == spec["branch_lengths"]
        assert t["d2"]["head"] == spec["d2_head"] and t["d1"]["head"] == spec["head"]
        return [t["total"], t["post"]] + [t[x][k] for x in ("d1", "d2") for k in V_COLS]

    tasks = read(P)
    sequences = {
        f + "-" + p: list(prepared([r for r in tasks if r["flow"] == f and r["policy"] == p]))
        for f in PLAN["sequence"]
        for p in ("ar_single", "deadline_tree")
    }

    def sequence(work):
        start = time.perf_counter_ns()
        for stage, batch in work:
            operate(stage, batch)
        return time.perf_counter_ns() - start

    meta = dict(
        cpu=subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        if sys.platform == "darwin"
        else platform.processor(),
        os=platform.platform(),
        python=platform.python_version(),
        torch=torch.__version__,
        transformers=transformers.__version__,
        safetensors=safetensors.__version__,
        tokenizers=tokenizers.__version__,
        threads=torch.get_num_threads(),
        interop=torch.get_num_interop_threads(),
        before=usage(),
        unit="ns",
        dtype=str(v.dtype),
        source=vars(time.get_clock_info("perf_counter")),
        mode="cpu/eager/no_kv/full_head",
        work=sha(P),
        plan=sha(BASE / "plan.json"),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        columns=dict(V=V_COLS, D=D_COLS),
    )
    start = time.perf_counter_ns()
    with torch.inference_mode():
        for k in sorted(keys):
            measure(k)
        for work in sequences.values():
            sequence(work)
        print("warm", len(keys), flush=True)
        for seed in PLAN["blocks"]:
            rows = [[k, *measure(k)] for k in samples(keys, seed)]
            seq = [[k, sequence(sequences[k])] for k in samples(sequences, seed)]
            save(out / f"{seed}.gz", rows)
            dump(out / f"seq-{seed}.json", seq)
            print("complete", seed, len(rows), flush=True)
    meta.update(after=usage(), wall_ns=time.perf_counter_ns() - start, hooks=calls)
    for h in handles:
        h.remove()
    selection(out)
    meta["sha256"] = {f.name: sha(f) for f in out.iterdir()}
    dump(out / "meta.json", meta)


def selection(out):
    from .online import design
    from specsim.forest_plan import plans, normalize
    from specsim.online import simulate

    jobs = {
        t["case_id"]: kw
        for t, kw in plans(normalize(canonical(design(2, 5))))
        if t["rule"] == "deadline" and t["policy"] != "ar_single"
    }
    rows = []

    def one(k):
        times = []
        simulate(**jobs[k], selection_ns=times)
        return times

    for key in jobs:
        one(key)
    for seed in PLAN["blocks"]:
        for k in samples(jobs, seed):
            rows.append([seed, k, one(k)])
    save(out / "selection.gz", rows)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
