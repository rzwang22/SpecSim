"""Standard library only. Regenerate the experiment domain and every billed input."""

from fractions import Fraction
from statistics import median
from itertools import product
from collections import Counter, defaultdict
from hashlib import sha256
from random import Random
from pathlib import Path
from functools import cache
import json, sys
from experiments.E014.reference import RESULT
from experiments.E016.reference import check, same, rows, unique, digest, FLOWS, HOLD, estimate
from .reference import expected, verify, name
from .legacy import calibration, ids, BASE, timing, CODES
from .snapshot import expand
from .inspection import inspect

DATA = RESULT / "E018"
BLOCKS = (18001, 18002, 18003)
MAIN = 1994
GROUPS = [sorted(set(FLOWS) - set(HOLD)), list(HOLD)]
ANCHORS = (700, 718, 719, 814, 817, 818, 882, 883, 1380, 1469, 1543, 1715, 1716, 1994, 2116, 2117, 2600)
SWITCH = (198, 199, 500, 962, 963, 1876, 1877)
TIER = ((7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000))


def case(f, r, q=MAIN, e=None, t=0, m="P", a="orig", j=0):
    return (a, j, f, r, q, q if e is None else e, t, m)


def comparisons():
    for f in FLOWS:
        for r in ("L", "IT"):
            for q, e in [(1469, 1994)] + {"S02": [(718, 719)], "S03": [(2116, 2117)]}.get(f, []):
                yield (f, r, q, e), [name(case(f, r, l, h)) for h in (q, e) for l in (q, e)]


def universe():
    for f, r in product(FLOWS, ("L", "IT")):
        for d in ANCHORS:
            yield case(f, r, d), "anchor"
        for t in SWITCH:
            yield case(f, r, t=t), "anchor"
        for d in (709, 2358):
            yield case(f, r, d), "inside"
        for b, m in product(BLOCKS, "DVR"):
            yield case(f, r, m=f"{b}_{m}"), "measured"
        for q, t in product((1469, 1994), (0, 500)):
            for a in ("spread", "gap"):
                yield case(f, r, q, t=t, a=a), "arrival"
            for j in range(1, 4):
                yield case(f, r, q, t=t, j=j), "mix"
    for f, r in product(FLOWS, "AIT"):
        yield case(f, r), "control"
    for (f, r, q, e), _ in comparisons():
        yield case(f, r, q, e), "split"
        yield case(f, r, e, q), "split"


def rebuild():
    keys = {}
    copies = {}
    jobs = []
    for f, r in product(FLOWS, ("L", "IT")):
        k = case(f, r)
        _, model = expected(k)
        for e in model["events"]:
            if e["event"] != "start":
                continue
            tok = e["physical_key"]
            s = e["stage"]
            logical = []
            batch = []
            for m in e.get("inputs", e.get("queries")):
                i = m["request_id"]
                n = len(m.get("prefix", m.get("root")))
                p = [ids(t[n:]) for t in m.get("paths", [])]
                logical.append([i, n, p])
                batch.append([CODES[i]["ids"] + ids(m.get("prefix", m.get("root"))), p])
            keys[tok] = ["pythia-e012-fp32-eager-noKV-layout13-v1", s, batch]
            same(tok, digest(keys[tok]), "physical")
            jobs.append(
                dict(
                    case=name(k),
                    step=e["step"],
                    key=tok,
                    logical=[s, logical],
                    stage=s,
                    pred=e["duration_us"],
                )
            )
            if e["step"] == 1 and ((s == "D1" and r == "L") or (s == "V" and r == "IT")):
                copies[f + "-" + s] = tok
    links = {
        (c, j): k
        for c, j, s, k in rows(RESULT / "E013/timing/links.gz")
        if s == "V" and k in calibration()
    }
    cal = {}
    for z in rows(RESULT / "E013/work.jsonl.gz"):
        k = links.get((z["case"], z["step"]))
        if k:
            batch = [[v["x"], v["paths"]] for v in z["members"]]
            same([len(x) for x, p in batch], calibration()[k]["H"], k)
            cal.setdefault(k, batch)
    check(cal.keys() == calibration().keys(), "85 keys")
    order = []
    for b in BLOCKS:
        rng = Random(b)
        for j in range(5):
            v = sorted(keys) + sorted(cal) + sorted(copies)
            rng.shuffle(v)
            order.append([b, j, v])
    protocol = dict(
        blocks=list(BLOCKS),
        pairs=5,
        warm=2,
        rules=["L", "IT"],
        replicas=[["IT", "V"], ["L", "D1"]],
        precision="cpu-fp32-eager-nokv",
        normalization=5000,
    )
    return dict(
        models=json.loads((BASE / "experiments/E012/plan.json").read_bytes())["models"],
        protocol=protocol,
        jobs=jobs,
        keys=keys,
        copies=copies,
        order=order,
        cal=cal,
    )


def clock(w, data, pr):
    check(set(data) == {"work", "env", "answers", "records"} and set(pr) == set(BLOCKS), "clock fields")
    same(data["work"], digest(w), "pre-registration")
    same(w, rebuild(), "physical manifest and order")
    records = unique(((x["block"], x["rep"], x["name"]), x) for x in data["records"])
    used = set()
    last = 0
    bank = defaultdict(lambda: defaultdict(list))
    for b, j, names in w["order"]:
        for k in names:
            tag = (b, j, k)
            x = records.pop(tag, None)
            check(x is not None and set(x) == set("at ns answer block rep name".split()), tag)
            check(type(x["block"]) is type(x["rep"]) is type(x["at"]) is int and x["at"] >= last, tag)
            code = x["answer"]
            check(code in data["answers"] and digest(data["answers"][code]) == code, (tag, "answer"))
            used.add(code)
            stage, batch = ("V", w["cal"][k]) if k in w["cal"] else w["keys"][w["copies"].get(k, k)][1:]
            timing(x["ns"], len(batch) * max(len(x) + len(p) for x, p in batch), stage, tag)
            ns = x["ns"]["total"]
            last = x["at"] + ns + x["ns"].get("build", 0) + x["ns"].get("select", 0)
            bank[b][k].append(ns)
    check(not records and used == data["answers"].keys(), "sample set")
    for b in BLOCKS:
        med = {k: sorted(vals)[2] for k, vals in bank[b].items()}
        mad = {k: sorted(abs(x - med[k]) for x in vals)[2] for k, vals in bank[b].items()}
        den = sorted(med[k] for k in w["cal"])[42]
        exact = {k: Fraction(5000 * med[k], den) for k in w["keys"]}
        ticks = {k: max(1, int(v + Fraction(1, 2))) for k, v in exact.items()}
        noise = {
            k: [bank[b][k][i] - bank[b][ref][i] for i in range(5)] for k, ref in w["copies"].items()
        }
        diffs = sorted(abs(x) for a in noise.values() for x in a)
        same(
            pr[b],
            dict(
                den=den,
                median=med,
                mad=mad,
                ticks=ticks,
                exact={k: str(x) for k, x in exact.items()},
                noise=noise,
                abs_median=median(diffs),
                peak=max(diffs),
            ),
            b,
        )
    return inspect(w, data)


def vector(s):
    p = list(s["people"].values())
    return [
        s["ticks"],
        sum(x["first"] - x["arrival"] for x in p),
        sum(x["last"] - x["arrival"] for x in p),
        sum(not any(x["late"]) for x in p),
        sum(not any(x["tiered"]["late"]) for x in p),
    ]


def diff(a, b):
    return [i - j for i, j in zip(a, b, strict=True)]


def effects(v):
    return [
        [a - x for x, a, b, y in zip(*v)],
        [b - x for x, a, b, y in zip(*v)],
        [x + y - a - b for x, a, b, y in zip(*v)],
    ]


def pairs(cases, wanted, report):
    tab = unique((((x, y), (d, ps)) for x, y, d, ps in report), map(tuple, wanted))
    for (x, y), val in tab.items():
        a, b = cases[x], cases[y]
        same(a["sources"], b["sources"], "pair sources")

        def metric(p):
            return [
                p["admit"] - p["arrival"],
                p["first"] - p["admit"],
                p["ttft"],
                p["response"],
                int(p["max_late"] == 0),
                int(p["tiered"]["max_late"] == 0),
            ]

        people = {i: diff(metric(p), metric(b["people"][i])) for i, p in a["people"].items()}
        same(val, [diff(vector(a), vector(b)), people], (x, y))


def boxes(cases, report):
    tab = unique((tuple(x), (links, m, d)) for x, links, m, d in report)
    for x, links in comparisons():
        states = [cases[y] for y in links]

        def changed(z):
            a, b = states[0]["path"], z["path"]
            return next(
                (j for j, (v, u) in enumerate(zip(a, b), 1) if u != v),
                None if len(a) == len(b) else min(len(a), len(b)) + 1,
            )

        same(
            tab.pop(x, None),
            [links, effects([vector(c) for c in states]), [changed(z) for z in states[1:3]]],
            x,
        )
    check(not tab, "extra box")


@cache
def proof(f, r, d):
    x, y = expected(case(f, r, d))
    path = []
    v = n = w = 0
    planes = defaultdict(list)
    people = {}
    for e in y["events"]:
        tag = e["event"]
        if tag == "arrival":
            people[e["request_id"]] = e
        if tag == "begin":
            mode = e["action"]
            w += e["changed"]
            n += mode == "L"
            state = sorted([z["request_id"], len(z["root"])] for z in e["frozen"])
            slots = e["slots"]
            num = 1000 * len(state)
        if tag == "select":
            num = e["winner"]["N"]
        if tag == "start" and e["stage"] == "V":
            cost = e["duration_us"]
            v += cost
            paths = sorted([z["request_id"], ids(p[-1:])[0]] for z in e["inputs"] for p in z["paths"])
            path.append([slots, state, mode, num, cost, paths, [v, n, w]])
        if tag == "commit":
            i = e["request_id"]
            same(e["t_us"], v + n * d, "time")
            planes[i].extend([[v, n, w]] * len(e["tokens"]))
    deadlines = {}
    totals = [[v, n, w]]
    for idx in (0, -1):
        c = list(map(sum, zip(*(t[idx] for t in planes.values()))))
        c[0] -= sum(x["t_us"] for x in people.values())
        totals.append(c)
    for i, values in planes.items():
        a = people[i]
        for term, (first, period) in (("tiered", TIER[a["rank"]]), ("equal", (14000, 6000))):
            slacks = [[a["t_us"] + first + period * j - z, u, t] for j, (z, u, t) in enumerate(values)]

            def last(tau):
                c = [(s - 1994 * u, t) if tau else (s, u) for s, u, t in slacks]
                if any(y == 0 and x < 0 for x, y in c):
                    return "never"
                return min((x // y for x, y in c if y), default="always")

            deadlines[i + "/" + term] = dict(d_last=last(False), tau_last=last(True), planes=slacks)
    return dict(path=path, coeff=totals, deadlines=deadlines)


def certificate(obj):
    # Induction on common predecessor states. Linear pairwise margins cannot
    # turn negative only in the interior when both inclusive endpoints pass.
    lo = 700
    prev = {}
    scan = []
    for seg in obj["segments"]:
        hi = seg["hi"]
        check(type(hi) is int and lo <= hi <= 2600 and seg["lo"] == lo, "hole")
        values = {}
        changes = []
        ds = [[0] * 3 for _ in range(3)]
        for f, r in product(FLOWS, ("L", "IT")):
            k = f + "-" + r
            left = proof(f, r, lo)
            same(left, proof(f, r, hi), (k, "missed transition", lo, hi))
            values[k] = left
            if prev and left["path"] != prev[k]["path"]:
                j, (x, y) = next(
                    (j, z) for j, z in enumerate(zip(prev[k]["path"], left["path"]), 1) if z[0] != z[1]
                )
                same(x[:3], y[:3], (k, "divergence"))
                changes.append([k, j, str(Fraction(y[3] * x[4] - x[3] * y[4], x[3] - y[3]))])
            for dst, src in zip(ds, left["coeff"]):
                for j, p in enumerate(src):
                    dst[j] += p if r == "IT" else -p
        check(not prev or changes, "unnecessary break")
        same(seg, dict(lo=lo, hi=hi, proof=values, delta=ds, changes=changes), ("segment", lo))
        scan.extend([d, *[a + d * b for a, b, t in ds]] for d in range(lo, hi + 1))
        prev = values
        lo = hi + 1
    check(lo == 2601 and set(obj) == {"scan", "segments"}, "incomplete scan")
    same(obj["scan"], scan, "integer domain")


def profiles(report, cases, pr, w, observed):
    jobs = defaultdict(list)
    pred = {}
    for job in w["jobs"]:
        k = job["key"]
        jobs[job["case"]].append(k)
        same(job["pred"], pred.setdefault(k, job["pred"]), "inconsistent quote")
    groups = unique(((b, (a, z)) for b, a, z in report), BLOCKS)
    for b, (errors, flows) in groups.items():
        check(flows.keys() == set(FLOWS), "groups")
        p = pr[b]
        ticks = p["ticks"]
        wape = {}
        for stage in ["D1", "V"]:
            freq = Counter(j["key"] for j in w["jobs"] if j["stage"] == stage)
            vals = []
            for weights in [freq, dict.fromkeys(freq, 1)]:
                cost = {k: Fraction(p["exact"][k]) for k in freq}
                vals.append(
                    str(
                        sum(abs(pred[k] - cost[k]) * m for k, m in weights.items())
                        / sum(cost[k] * m for k, m in weights.items())
                    )
                )
            wape[stage] = vals
        same(errors, wape, b)
        for f, z in flows.items():
            factors = {}
            fixed = {}
            metrics = {}
            count = {}
            for r in ("IT", "L"):
                v = []
                base = name(case(f, r))
                count[r] = Counter(jobs[base])
                for mode in "PDVR":
                    u = name(case(f, r, m="P" if mode == "P" else str(b) + "_" + mode))
                    c = cases[u]
                    same(c["path"], cases[base]["path"], (u, "membership/trees"))
                    seq = observed[u]
                    same([x[2] for x in seq], jobs[base], (u, "M/R identities"))
                    v.append(vector(c))
                    fixed[r + "/" + mode] = dict(
                        schedule=seq,
                        model=sum(y - x for *_, x, y in seq),
                        idle=c["idle"],
                        delivery={i: g["delivery"] for i, g in c["people"].items()},
                        admit={i: g["admit"] for i, g in c["people"].items()},
                    )
                metrics[r] = v
                factors[r] = effects(v)
            vals = [diff(a, y) for a, y in zip(metrics["IT"], metrics["L"])]
            factors["pair"] = effects(vals)
            diffcount = count["IT"].copy()
            diffcount.subtract(count["L"])
            residual = [
                [k, n, w["keys"][k][1], pred[k], ticks[k], n * (ticks[k] - pred[k])]
                for k, n in sorted(diffcount.items())
                if n
            ]
            shared = sum(min(v, count["IT"][k]) for k, v in count["L"].items())
            error = sum(x[-1] for x in residual)
            same(error, vals[-1][0] - vals[0][0], "residual")
            deployed = "IT" if vals[0][0] < 0 else "L"
            loss = metrics[deployed][-1][0] - min(v[-1][0] for v in metrics.values())
            same(
                z,
                dict(
                    values=vals,
                    effects=factors,
                    shared=shared,
                    residual=residual,
                    error=error,
                    absolute=abs(error),
                    regret=loss,
                    fixed=fixed,
                ),
                (b, f, "contrast"),
            )


def audit(folder):
    w = rebuild()
    same(rows(DATA / "work.gz"), [w], "frozen physical domain")
    pr = unique(rows(folder / "prices.gz"), BLOCKS)
    same(rows(folder / "scores.gz"), [clock(w, expand(DATA / "cpu.gz"), pr)], "scores")
    (proof_data,) = rows(folder / "proof.gz")
    certificate(proof_data)
    runs = unique(universe())
    check(len(runs) == 944, "domain")
    cases = unique(rows(folder / "cases.gz"), map(name, runs))
    manifest = unique(((x[0], x[1:]) for x in rows(folder / "manifest.gz")), cases)
    wanted = []
    observed = {}
    for k, section in runs.items():
        a, j, f, r, q, e, t, m = k
        u = name(k)
        file = folder / "raw" / (u + ".gz")
        (raw,) = rows(file)
        x = verify(k, raw, None if m == "P" else pr[int(m.split("_")[0])]["ticks"])
        same(cases[u], x, (u, "row"))
        same(
            manifest[u],
            [
                section,
                k,
                len(raw["events"]),
                len(raw["registrations"]),
                sha256(file.read_bytes()).hexdigest(),
                digest(raw["registrations"]),
                digest(x),
            ],
            u,
        )
        if a == "orig" and j == 0 and q == e == MAIN and t == 0 and r in ("IT", "L"):
            observed[u] = [
                [v["step"], v["stage"], v["physical_key"], v["t_us"], v["t_us"] + v["duration_us"]]
                for v in raw["events"]
                if v["event"] == "start"
            ]
        if r == "IT":
            wanted.append([u, name(case(f, "L", q, e, t, m, a, j))])
    for f in FLOWS:
        for x, y in (("I", "L"), ("T", "L"), ("IT", "I"), ("IT", "T"), ("IT", "A")):
            wanted.append([name(case(f, x)), name(case(f, y))])
    pairs(cases, wanted, rows(folder / "pairs.gz"))
    boxes(cases, rows(folder / "boxes.gz"))
    profiles(rows(folder / "analysis.gz"), cases, pr, w, observed)
    for t, (second, last, x) in zip(range(124, 127), rows(folder / "hand.gz"), strict=True):
        # abc stubs and an empty tree. First and second sync; q enters
        # immediately iff its time is <= that of the second settlement.
        log = x["events"]
        v = estimate(0)
        single = v[0][0]
        s = 2 * single + MAIN + t
        end = s + t + (v[5][0] if s >= 11847 else v[1][0] + single)
        same([second, last], [s, end], ("hand", t))
        same(
            [(e["request_id"], e["t_us"]) for e in log if e["event"] == "arrival"],
            [("p", 0), ("q", 11847)],
            "arrival",
        )
        same([e["token"] for e in log if e["event"] == "target_read"], list("abcd"), "reads")
    from .check_views import verify_views

    verify_views(folder, expand(DATA / "cpu.gz"))
    print("independent", len(cases), len(wanted), len(observed), len(w["jobs"]))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
