"""Standard-library numerical evidence, without production cost or choice evaluators."""

from random import Random
from itertools import product
from statistics import median
from fractions import Fraction
from collections import defaultdict
from functools import cache
import math, json
from experiments.E018.audit import rebuild as prior
from experiments.E018.inspection import inspect
from experiments.E018.legacy import ids
from .reference import (
    DATA,
    PLAN,
    S,
    N,
    A,
    NEW,
    inputs,
    expected,
    rows,
    check,
    same,
    unique,
    digest,
    name,
)
from .checks import verdict


def trace(c):
    task = (DATA.parents[1] / "docs/tasks/SpecSim-E019.md").read_text()
    lines = task.split("```jsonl\n")[1].split("```")[0].splitlines()
    prompts = {
        f + a: p for f, *group in map(json.loads, lines) for a, p in zip("ABCD", group, strict=True)
    }
    same(PLAN["prompts"], prompts, "prompt bytes")
    base = json.loads((DATA.parents[1] / "experiments/E012/plan.json").read_bytes())
    same(PLAN["models"], base["models"], "models")
    check(len(set(prompts.values()) | set(base["prompts"].values())) == 64, "distinct")

    def token(x):
        return type(x) == int and 0 <= x < 50277

    def finite(x):
        return type(x) in (int, float) and math.isfinite(x)

    for i, r in unique(((x["id"], x) for x in c), prompts).items():
        y = r["tokens"]
        check(0 < len(y) <= 12 and (len(y) == 12 or y[-1] == 0) and 0 not in y[:-1], "EOS")
        check(
            r["ids"]
            and all(map(token, r["ids"] + y))
            and len(r["draft"]) == len(r["target"]) == len(y),
            i,
        )
        same(r["full"], y, "causal")
        for n, t in enumerate(y):
            for k, side in [(1, "target"), (2, "draft")]:
                z = r[side][n]
                e = z["edges"]
                raw = z["raw"]
                check(
                    type(raw) is list
                    and len(raw) == k
                    and all(type(u) is int and 0 <= u < 50304 for u in raw)
                    and len(set(raw)) == k,
                    "unmasked ids",
                )
                check(len(e) == k and len({a["id"] for a in e}) == k, "top k")
                check(all(finite(z[j]) and z[j] >= 0 for j in ("margin", "boundary")), "boundary")
                check(
                    [q for q in z["raw"] if q < 50277]
                    == [q["id"] for q in e][: sum(x < 50277 for x in z["raw"])]
                    and len(z["raw"]) == k,
                    "raw",
                )
                for j, a in enumerate(e):
                    check(
                        token(a["id"])
                        and type(a["rank"]) is int
                        and a["rank"] == j + 1
                        and finite(a["logit"])
                        and finite(a["p"])
                        and 0 < a["p"] <= 1,
                        "candidate",
                    )
                    same(a["u"], int(1000000 * a["p"]), "ppm")
                check(sum(a["p"] for a in e) <= 1 + 1e-14, "mass")
                if k == 1:
                    same(e[0]["id"], t, "greedy")
                    p = e[0]["p"]
                    q = p * math.exp(-z["margin"])
                    check(
                        z["boundary"] == z["margin"]
                        and p + q <= 1 + 1e-12
                        and p + 50276 * q >= 1 - 1e-12,
                        "top-one mass",
                    )
                    continue
                a, b = e
                check((a["logit"], -a["id"]) > (b["logit"], -b["id"]), "order")
                same(a["logit"] - b["logit"], z["margin"], "margin")
                check(math.isclose(b["p"] / a["p"], math.exp(-z["margin"]), rel_tol=1e-12), "odds")
                third = b["p"] * math.exp(-z["boundary"])
                check(
                    a["p"] + b["p"] + third <= 1 + 1e-12
                    and a["p"] + b["p"] + 50275 * third >= 1 - 1e-12,
                    "missing mass",
                )


@cache
def manifest():
    jobs = []
    copies = {}
    keys = {}
    pred = []
    widths = defaultdict(int)
    codes, _ = inputs()
    for group, t in product((S, N), (0, 750, 1700)):
        data = []
        times = {f: {} for f in group}
        for f, a in product(group, A):
            k = name(f, a, 0, t)
            z, raw = expected(k)
            data.append([k, z])
            times[f][a] = z["ticks"]
            if t:
                continue
            for e in raw["events"]:
                if e["event"] != "start":
                    continue
                s = e["stage"]
                h = e["physical_key"]
                if s == "V":
                    u = e["execution"]
                    widths[f[0], u["S"], u["source"], u["fallback"]] += 1
                logical = []
                batch = []
                for m in e.get("queries", e.get("inputs")):
                    i = m["request_id"]
                    seq = ids(m.get("root", m.get("prefix")))
                    paths = [ids(p)[len(seq) :] for p in m.get("paths", [])]
                    logical.append([i, len(seq), paths])
                    batch.append([codes[i]["ids"] + seq, paths])
                keys[h] = ["pythia-e012-fp32-eager-noKV-layout13-v1", s, batch]
                same(h, digest(keys[h]), "input binding")
                jobs.append(
                    dict(
                        case=k,
                        stage=s,
                        key=h,
                        pred=e["duration_us"],
                        logical=[s, logical],
                        step=e["step"],
                    )
                )
                if e["step"] == 1 and (a, s) in [("IT", "V"), ("L", "D1")]:
                    copies[f + "-" + s] = h
        choices = []
        for arms in (A[1:], A):
            u = {f: {a: times[f][a] for a in arms} for f in group}
            choices.append(verdict(u, u, dict.fromkeys(group, 1)))
        pred.append([group[0][0], t, data, choices])
    earlier = prior()
    cal = earlier["cal"]
    order = []
    for b in NEW[1:]:
        rng = Random(b)
        for j in range(5):
            tasks = sorted(keys) + sorted(cal) + sorted(copies)
            rng.shuffle(tasks)
            order.append([b, j, tasks])
    protocol = dict(earlier["protocol"], blocks=list(NEW[1:]), rules=list(A))
    same(PLAN["bench"], protocol, "plan")
    same(
        PLAN["transfer"],
        dict(P=pred[0][3][1]["P"], pair=pred[0][3][0]["choice"], triple=pred[0][3][1]["choice"]),
        "transfer",
    )
    return (
        dict(
            keys=keys,
            protocol=protocol,
            models=earlier["models"],
            cal=cal,
            order=order,
            copies=copies,
            jobs=jobs,
        ),
        pred,
        sorted(widths.items()),
    )


def clock(w, r):
    same(sorted(r), sorted(["answers", "work", "env", "records"]), "cpu")
    same(r["work"], digest(w), "manifest")
    records = unique(((x["block"], x["rep"], x["name"]), x) for x in r["records"])
    used = set()
    end = 0
    data = defaultdict(lambda: defaultdict(list))
    for b, j, names in w["order"]:
        for k in names:
            tag = (b, j, k)
            x = records.pop(tag, None)
            check(x and set(x) == set("at done block rep name ns answer".split()), tag)
            check(
                all(type(x[f]) == int for f in ("at", "done", "rep", "block")) and x["at"] >= end, tag
            )
            stage, batch = ("V", w["cal"][k]) if k in w["cal"] else w["keys"][w["copies"].get(k, k)][1:]
            a = x["ns"]
            fields = set("read total forward calls head".split())
            if stage == "D1":
                fields.update(["build", "select"])
            check(set(a) == fields and all(type(y) == int and y > 0 for y in a.values()), tag)
            check(
                a["calls"] == 1 and a["head"] == len(batch) * max(len(x) + len(p) for x, p in batch),
                tag,
            )
            end = x["done"]
            check(
                end - x["at"] >= a["total"] + a.get("build", 0) + a.get("select", 0)
                and a["total"] >= a["read"] + a["forward"],
                tag,
            )
            h = x["answer"]
            check(h in r["answers"] and digest(r["answers"][h]) == h, tag)
            used.add(h)
            data[b][k].append(a["total"])
    check(not records and used == r["answers"].keys(), "record domain")
    out = {}
    for b, bank in data.items():
        middle = {k: sorted(x)[2] for k, x in bank.items()}
        den = sorted(middle[k] for k in w["cal"])[42]
        deviations = {k: sorted(abs(u - middle[k]) for u in x)[2] for k, x in bank.items()}
        exact = {k: Fraction(5000 * middle[k], den) for k in w["keys"]}
        noise = {k: [bank[k][i] - bank[ref][i] for i in range(5)] for k, ref in w["copies"].items()}
        all_diff = [abs(x) for xs in noise.values() for x in xs]
        out[b] = dict(
            den=den,
            median=middle,
            mad=deviations,
            exact={k: str(q) for k, q in exact.items()},
            ticks={k: max(1, int(q + Fraction(1, 2))) for k, q in exact.items()},
            noise=noise,
            abs_median=median(all_diff),
            peak=max(all_diff),
        )
    return out


def validate(w, p, r):
    trace(rows(DATA / "trace.gz"))
    frozen, forecasts, widths = manifest()
    same(w, frozen, "pre-timing schedule")
    same([[g, t, [[k, z] for k, _, z in seq], d] for g, t, seq, d in p], forecasts, "P freeze")
    rates = clock(w, r)
    codes, (_, _, targets, _) = inputs()
    diag = inspect(w, r, corpus=(codes, targets, rows(DATA / "trace.gz")))
    return rates, diag, widths
