"""Optional independent CPU diagnostic. No simulation consumes this file."""

import platform, sys, json
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns as clock
from experiments.E013.bench import mapping, physical, shape, b
from experiments.E013.work import save, canonical, read

PLAN = json.loads(Path(__file__).with_name("plan.json").read_bytes())["bench"]


def sample():
    keys, _ = mapping()
    chosen = {}
    for k, r in sorted(keys.items()):
        if not k.startswith("train/D/"):
            continue
        s = shape("D", r["members"])
        h, n = s["S"], len(s["branch_lengths"])
        if s["m"] == 2 and n == 4:
            chosen.setdefault("width" + str(sum(h > j for j in (8, 16, 24))), k)
            if h in (8, 16, 24):
                chosen.setdefault("cross", k)
        if not n:
            chosen.setdefault("empty", k)
        if n and s["m"] == 1:
            chosen.setdefault("tail", k)
    if len(chosen) != 6:
        raise ValueError(chosen)
    return chosen


def shallow(net, batch, stage=b.stage):
    start = clock()
    first, info = stage(net, [m["x"] for m in batch], 2)
    pool = [[[[i], u // 1000] for i, u in row] for row in first]
    return pool, dict(total=clock() - start, d1=info)


def run(out):
    torch, d, v = b.load()
    keys, links = mapping()
    group = sample()
    refs = sorted(
        {
            k
            for (c, j, a), k in links.items()
            if k.startswith("train/V/") and "-ar_single#" in c and len(keys[k]["members"]) == 2
        }
    )
    cases = sorted(set(group.values()))
    manifest = {}
    answers = {}
    data = {}
    for k in cases + refs:
        ms = keys[k]["members"]
        modes = ("V",) if k in refs else ("L", "F", "V")
        manifest[k] = dict(
            case=keys[k]["case"],
            step=keys[k]["step"],
            shapes={s: shape(s, ms) for s in (("V",) if k in refs else ("D", "V"))},
        )
        answers[k] = {}
        for a in modes:
            data[k, a] = physical(ms, "V" if a == "V" else "D")
    calls = []

    def hook(*args):
        calls.append(1)

    handles = [net.register_forward_hook(hook) for net in (d, v)]

    def measure(k, a):
        calls.clear()
        batch = data[k, a]
        if a == "V":
            ans, info = b.verify(v, batch)
        elif a == "L":
            ans, info = shallow(d, batch)
        else:
            ans, info = b.draft(d, batch)
        n = 1 + int(a == "F" and bool(manifest[k]["shapes"]["D"]["branch_lengths"]))
        if len(calls) != n or canonical(answers[k].setdefault(a, ans)) != canonical(ans):
            raise ValueError((k, a, "forward/output"))
        return [k, a, len(calls), info]

    rows = []
    with torch.inference_mode():
        for _ in range(PLAN["warm"]):
            for pair in data:
                measure(*pair)
        for k in cases:
            if answers[k]["L"] != [x[:2] for x in answers[k]["F"]]:
                raise ValueError((k, "different shallow pool"))
        for seed in PLAN["blocks"]:
            order = Random(seed)
            for r in range(PLAN["pairs"]):
                tasks = list(data)
                order.shuffle(tasks)
                for pair in tasks:
                    rows.append([seed, r, *measure(*pair)])
    for h in handles:
        h.remove()
    env = dict(
        platform=platform.platform(),
        machine=platform.machine(),
        torch=str(torch.__version__),
        python=platform.python_version(),
        dtype=str(d.dtype),
        threads=torch.get_num_threads(),
        interop=torch.get_num_interop_threads(),
        plan=PLAN,
        sample=group,
    )
    save(out, [env, manifest, answers, *rows])
    report(out)


def report(out):
    from experiments.E016.fit import keys

    env, manifest, answers, *rows = read(out)
    hist = {k: v for k, s, v in keys()}
    print(env)
    for seed in PLAN["blocks"]:

        def med(k, a, label=None):
            return median(
                (info[label] if label else info)["total"]
                for s, r, i, t, c, info in rows
                if (s, i, t) == (seed, k, a)
            )

        den = median(med(k, "V") for k in manifest if k.startswith("train/V/"))
        for k in sorted(set(env["sample"].values())):
            ns = [med(k, "L"), med(k, "F"), med(k, "V"), med(k, "F", "d1"), hist[k][1]]
            print(seed, k, den, *ns, *(round(t * 5000 / den, 3) for t in ns[:4]))


if __name__ == "__main__":
    (report if sys.argv[1] == "report" else run)(Path(sys.argv[2]))
