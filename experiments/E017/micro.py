"""Optional CPU diagnostic. Nothing here is an input to the simulation."""

import platform, sys
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns as ns
from experiments.E012.codec import unpack
from experiments.E013.bench import mapping, physical, b, shape
from experiments.E013.work import CODES, save, read
from experiments.E014.frozen import public, MemberTime
from experiments.E016.fit import fit
from specsim.staged import best
from .matrix import P, trial

PLAN = P["bench"]


def sample():
    out = {}
    for f in PLAN["flows"]:
        for r in PLAN["rules"]:
            raw, _ = trial(("orig", "4902", 0, f, "equal", r))
            log = raw["events"]
            rounds = [e for e in log if e["event"] == "begin"]
            refill = next(e for e in rounds if set(e["slots"]) & {f + "C", f + "D"})
            for first in (rounds[0], refill, rounds[-1]):
                j = first["step"]
                part = [e for e in log if e["step"] == j]
                costs = {e["stage"]: e["duration_us"] for e in part if e["event"] == "start"}
                slots = next(e["inputs"] for e in part if e["event"] == "start" and e["stage"] == "V")
                members = []
                for x in slots:
                    i, p = x["request_id"], x["prefix"]
                    own = [e for e in part if e["request_id"] == i]
                    pool = [
                        [unpack(z[len(p) :]), q]
                        for e in own
                        if e["event"] == "read"
                        for z, q in e["nodes"]
                    ]
                    members.append(
                        dict(
                            id=i,
                            x=CODES[i]["ids"] + unpack(p),
                            prefix=unpack(p),
                            paths=[unpack(z[len(p) :]) for z in x["paths"]],
                            pool=pool,
                            reads=[unpack(e["token"])[0] for e in own if e["event"] == "target_read"],
                            commit=unpack(
                                next("".join(e["tokens"]) for e in own if e["event"] == "commit")
                            ),
                        )
                    )
                out[f"{f}/{r}/{j}"] = dict(
                    members=members,
                    mode=first["action"],
                    pred=costs,
                    kind="first" if j == 1 else "refill" if first == refill else "last",
                    shape={
                        a: [
                            len(members),
                            max(len(x["x"]) + (len(x["paths"]) if a == "V" else 0) for x in members),
                        ]
                        for a in costs
                    },
                    winner=next((e["winner"] for e in part if e["event"] == "select"), None),
                )
    return out


def check(key, case, stage, ans):
    for m, a in zip(case["members"], ans, strict=True):
        if stage == "D1":
            if a != m["pool"]:
                yield [key, m["id"], stage, a, m["pool"]]
        else:
            i = 0
            tokens = []
            for _ in range(12 - len(m["prefix"])):
                tokens.append(a[i])
                if len(tokens) > 1 or tokens not in m["paths"] or not a[i]:
                    break
                i = 1 + m["paths"].index(tokens)
            if tokens != m["reads"] or tokens != m["commit"]:
                yield [key, m["id"], stage, tokens, m["reads"], m["commit"]]


def run(out):
    if out.exists():
        raise FileExistsError(out)
    torch, d, v = b.load()
    curve = fit()[0]
    cases = sample()
    keys, links = mapping()
    refs = sorted(
        {
            k
            for (c, j, a), k in links.items()
            if k.startswith("train/V/") and "-ar_single#" in c and len(keys[k]["members"]) == 2
        }
    )
    if len(refs) != 85:
        raise ValueError("denominator")
    data = {(k, a): physical(c["members"], a) for k, c in cases.items() for a in c["pred"]}
    data.update({(k, "V"): physical(keys[k]["members"], "V") for k in refs})
    errors = []
    rows = []
    answers = {}
    calls = []
    handles = [n.register_forward_hook(lambda *_: calls.append(1)) for n in (d, v)]

    def measure(k, a):
        calls.clear()
        batch = data[k, a]
        if a == "V":
            ans, info = b.verify(v, batch)
        else:
            raw, info = b.stage(d, [x["x"] for x in batch], 2)
            clock = ns()
            ans = [[[[i], u // 1000] for i, u in row] for row in raw]
            members = sorted(
                [dict(x, pool=y) for x, y in zip(cases[k]["members"], ans, strict=True)],
                key=lambda m: m["id"],
            )
            clocks = [
                MemberTime(x["id"], n, 0, 1, 1, len(x["prefix"]), True) for n, x in enumerate(members)
            ]
            view = public(members, clocks, 0, cases[k]["pred"]["D1"])
            h = tuple(len(x["x"]) for x in members)
            split = ns()
            winner = best(view, h, curve)
            info.update(build=split - clock, select=ns() - split)
            if winner != cases[k]["winner"]:
                errors.append([k, "selection", winner, cases[k]["winner"]])
        if len(calls) != 1:
            raise ValueError("forward")
        if k in cases:
            errors.extend(check(k, cases[k], a, ans))
            if answers.setdefault(k + "/" + a, ans) != ans:
                errors.append([k, a, "unstable", ans])
        return info

    with torch.inference_mode():
        for _ in range(PLAN["warm"]):
            for k, a in data:
                measure(k, a)
        for seed in PLAN["blocks"]:
            rng = Random(seed)
            for j in range(PLAN["pairs"]):
                order = list(data)
                rng.shuffle(order)
                for k, a in order:
                    rows.append([seed, j, k, a, measure(k, a)])
    for h in handles:
        h.remove()
    env = dict(
        plan=PLAN,
        platform=platform.platform(),
        machine=platform.machine(),
        python=platform.python_version(),
        torch=str(torch.__version__),
        dtype=str(d.dtype),
        threads=torch.get_num_threads(),
        interop=torch.get_num_interop_threads(),
        attention=v.config._attn_implementation,
        cache=False,
        refs={k: shape("V", keys[k]["members"]) for k in refs},
    )
    save(out, [env, cases, answers, errors, *rows])
    report(out)


def report(out):
    from experiments.E018.legacy import validate

    validate(out)
    env, cases, ans, errors, *rows = read(out)
    print({k: v for k, v in env.items() if k != "refs"})
    print("samples", len(cases), "timed", len(rows), "errors", len(errors), errors[:1])
    print(
        "block case phase m S paired_A median_ns MAD_ns forward_ns build_ns select_ns ticks estimate error"
    )
    for seed in PLAN["blocks"]:

        def values(k, a, h="total"):
            return [x.get(h, 0) for s, j, i, z, x in rows if (s, i, z) == (seed, k, a)]

        den = median(median(values(k, "V")) for k in env["refs"])
        print("den", seed, den)
        for k, c in cases.items():

            def state(rec):
                return [(m["id"], m["prefix"]) for m in rec["members"]]

            pair = next((z for z, u in cases.items() if "/A/" in z and state(u) == state(c)), "-")
            for a, p in c["pred"].items():
                t = values(k, a)
                m = median(t)
                print(
                    seed,
                    k,
                    a,
                    *c["shape"][a],
                    pair,
                    m,
                    median(abs(x - m) for x in t),
                    *(median(values(k, a, h)) for h in ["forward", "build", "select"]),
                    round(m * 5000 / den, 3),
                    p,
                    round(p - m * 5000 / den, 3),
                )


if __name__ == "__main__":
    {"run": run, "report": report, "export": lambda p: save(p, [sample()])}[sys.argv[1]](
        Path(sys.argv[2])
    )
