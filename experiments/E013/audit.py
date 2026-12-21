"""Standalone integer/path and clock reference. No execution or estimator imports."""

from collections import defaultdict, Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
import gzip, json, math, sys

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/E013"
PLAN = json.loads((ROOT / "experiments/E013/plan.json").read_bytes())
TRACE = DATA.parent / "E012/trace"
SEEDS = PLAN["blocks"]
META = "60560adb939e219e8544bce2d3cb1e72364e686872c4fcb026ae8fdb560b0647"


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def distinct(pairs):
    out = {}
    for k, v in pairs:
        need(k not in out, ("duplicate JSON field", k))
        out[k] = v
    return out


def dec(p):
    return json.loads(p.read_bytes(), object_pairs_hook=distinct)


def lines(p):
    with gzip.open(p, "rt") as f:
        return [json.loads(row, object_pairs_hook=distinct) for row in f]


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def stable(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def capture(path):
    meta = dec(path / "meta.json")
    return (
        meta,
        lines(path / "keys.gz"),
        lines(path / "links.gz"),
        [lines(path / f"{s}.gz") for s in SEEDS],
    )


def rebuild():
    specs, refs = {}, []
    stages = Counter()
    for w in lines(DATA / "work.jsonl.gz"):
        group = "train" if w["flow"] in {"S01", "S04", "S05", "S06"} else "hold"
        m = w["members"]
        h = [len(a["x"]) for a in m]
        depths = [[len(p) for p in a["paths"]] for a in m]
        ext = [
            len([p for p, q in a["pool"] if len(p) == 1 and p[0] and len(a["prefix"]) + 1 < 12])
            for a in m
        ]
        branches = [l + 1 for l, n in zip(h, ext) for _ in range(n)]
        for stage in ("D", "V"):
            if stage == "D" and w["policy"] == "ar_single":
                continue
            lens = h if stage == "D" else [len(a["x"]) + len(a["paths"]) for a in m]
            s = max(lens)
            info = {"m": len(m), "H": h, "S": s, "pad": sum(s - l for l in lens), "head": len(m) * s}
            if stage == "V":
                info.update(depths=depths, L=sum(1 + len(t) for t in depths))
            else:
                count = len(branches) * max(branches, default=0)
                info.update(
                    expand=ext, branch_lengths=branches, d2_head=count, d2_pad=count - sum(branches)
                )
            key = "/".join([group, stage, sha256(stable(info)).hexdigest()[:16]])
            specs.setdefault(key, dict(shape=info, case=w["case"], step=w["step"]))
            refs.append([w["case"], w["step"], stage, key])
            if w["flow"] in ("S02", "S07") and w["policy"] in ("ar_single", "deadline_tree"):
                stages[stage] += 1 + int(stage == "D" and bool(branches))
    return specs, sorted(refs), stages


def validate(meta, keys, links, raw):
    need(
        meta["unit"] == "ns"
        and meta["dtype"] == "torch.float32"
        and meta["threads"] == meta["interop"] == 1,
        "unit/backend",
    )
    need(
        meta["work"] == digest(DATA / "work.jsonl.gz")
        and meta["plan"] == digest(ROOT / "experiments/E013/plan.json"),
        "inputs",
    )
    specs, refs, calls = rebuild()
    lookup = dict(keys)
    need(len(keys) == len(lookup) == 654 and sorted(links) == refs, "identity or reference")
    need({k: v for k, v in keys if not k.startswith("probe/")} == specs, "shape binding")
    for key, v in keys:
        stage = key.split("/")[1]
        calls[stage] += 1 + int(stage == "D" and v["shape"]["d2_head"] > 0)
    need(dict(meta["hooks"]) == {k: 16 * n for k, n in calls.items()}, "model calls")
    for seed, rows in zip(SEEDS, raw, strict=True):
        rng = Random(seed)
        expected = []
        for _ in range(5):
            order = sorted(lookup)
            rng.shuffle(order)
            expected += order
        need([r[0] for r in rows] == expected, "sampling order")
        for k, *x in rows:
            s = lookup[k]["shape"]
            need(all(type(v) is int and v >= 0 for v in x), "ns")
            if "/D/" in k:
                total, post, d1, f1, r1, c1, h1, d2, f2, r2, c2, h2 = x
                need(
                    h1 == s["head"] and h2 == s["d2_head"] and c1 == 1 and c2 == int(h2 > 0),
                    "D2 presence",
                )
                need(
                    (0 < f1 <= d1 - r1) and (0 < f2 <= d2 - r2 if h2 else d2 == f2 == r2 == 0),
                    "D stages",
                )
                need(total >= d1 + d2 and post == total - d1 - d2 + r1 + r2, "D time")
            else:
                total, f, r, c, h = x
                need(c == 1 and s["head"] == h and h >= s["L"] and 0 < f <= total - r, "V charge")
    need(
        meta == dec(DATA / "timing/meta.json") and digest(DATA / "timing/meta.json") == META, "receipt"
    )
    for s, records in zip(SEEDS, raw):
        need(records == lines(DATA / f"timing/{s}.gz"), "changed observations")
    need(lookup == dict(lines(DATA / "timing/keys.gz")), "controls")


def at(a, q):
    pos = Fraction(len(a) - 1) * q / 100
    xs = sorted(a)
    i = math.floor(pos)
    return float(xs[i] + (pos - i) * (xs[math.ceil(pos)] - xs[i]))


def domain(name, actual, wanted):
    count = Counter(iter(actual))
    expected = set(wanted)
    duplicate = sorted(k for k, n in count.items() if n != 1)
    missing = sorted(expected - count.keys())
    extra = sorted(count.keys() - expected)
    need(
        not (missing or extra or duplicate),
        (name, "duplicate", duplicate[:1], "missing", missing[:1], "extra", extra[:1]),
    )


def scenario_domain(results, books, priced):
    intended = ("equal", "tiered") if priced else ("tiered",)
    roles = ("ar_single", "fill", "cap1", "root_only", "efficiency", "tree_guard", "deadline_tree")
    wanted = {
        (g, f"S{j:02}", t, p) for g in books for j in range(1, 9) for t in intended for p in roles
    }
    domain("scenarios", ((r["grid"], r["flow"], r["goal"], r["policy"]) for r in results), wanted)


def auxiliary(report, timing, refs):
    sequence = {f + "-" + p for f in PLAN["sequence"] for p in ("ar_single", "deadline_tree")}
    domain("sequence", report["sequence"], sequence)
    for seed in SEEDS:
        src = dec(timing / f"seq-{seed}.json")
        need(
            Counter(k for k, v in src) == Counter({k: PLAN["repeats"] for k in sequence})
            and all(type(v) is int and v > 0 for k, v in src),
            ("sequence blocks", seed),
        )
    jobs = Counter(cid for cid, step, stage, key in refs if stage == "D")
    calls = defaultdict(list)
    counts = Counter()
    for seed, cid, ns in lines(timing / "selection.gz"):
        need(
            cid in jobs
            and seed in SEEDS
            and len(ns) == jobs[cid]
            and all(type(n) is int and n > 0 for n in ns),
            ("selection input", cid),
        )
        counts[seed, cid] += 1
        calls[cid.split("-")[2]].extend(ns)
    need(counts == Counter({(s, c): PLAN["repeats"] for s in SEEDS for c in jobs}), "selection blocks")
    domain("selection", report["selection"], calls)
    for policy, x in calls.items():
        expected = dict(n=len(x), quartiles=[at(x, q) for q in (25, 50, 75, 95)])
        need(expected == report["selection"][policy], ("selection", policy))


def independent(timing, results):
    meta, keys, refs, raw = capture(timing)
    validate(meta, keys, refs, raw)
    groups = defaultdict(list)
    count = Counter(r[-1] for r in refs)
    ar = {k for cid, j, stage, k in refs if "-ar_single#" in cid}
    spec = {k: x["shape"] for k, x in keys}
    for block, rr in zip(SEEDS, raw):
        for k, *values in rr:
            groups[k, str(block)].append(values)
            groups[k, "pooled"].append(values)
    mids = {(k, b): list(map(median, zip(*a))) for (k, b), a in groups.items()}
    summary = lines(results / "summary.gz")
    domain("summary", (r[0] for r in summary), spec)
    periods = {"pooled", *map(str, SEEDS)}
    for k, _, means in summary:
        domain(k, means, periods)
    for k, q, means in summary:
        need(
            q == [at([x[0] for x in groups[k, "pooled"]], p) for p in [25, 50, 75, 95]],
            ("quartiles", k),
        )
        for period, v in means.items():
            need(
                v == dict(zip(meta["columns"][k.split("/")[1]], mids[k, period], strict=True)),
                ("block", k, period),
            )
    report = dec(results / "metrics.json")
    domain("metrics", report, ["prices", "frequency", "unique", "sequence", "selection"])
    domain("price blocks", report["prices"], periods)
    auxiliary(report, timing, refs)
    prices = {}
    for period in ["pooled", *map(str, SEEDS)]:
        d = []
        v = []
        for k, s in spec.items():
            if k.startswith("train/") and s["m"] == 2:
                if k in ar and "/V/" in k:
                    v.append(Fraction(mids[k, period][0]))
                if len(s.get("branch_lengths", ())) == 4:
                    d.append(Fraction(mids[k, period][0]))
        a, b = median(d), median(v)
        ratio = a / b * 5000
        tick = max(1, (ratio.numerator * 2 + ratio.denominator) // (ratio.denominator * 2))
        prices[period] = tick
        need(
            report["prices"][period]
            == dict(D_ns=str(a), V_ns=str(b), D_n=len(d), V_n=len(v), D_tick=tick, V_tick=5000),
            "tick",
        )
    for label in ("frequency", "unique"):
        weighted = label == "frequency"

        def multiple(k):
            return count[k] if weighted else 1

        def bins(k):
            s = spec[k]
            if "/D/" in k:
                yield ("D1", s["m"], s["S"], 2)
                lengths = s["branch_lengths"]
                if lengths:
                    yield ("D2", len(lengths), max(lengths), 7)
            else:
                yield ("V", s["m"], s["S"], 0)

        def lookup(t, m, x):
            b = 0 if x <= 8 else 1 if x <= 16 else 2 if x <= 24 else 3
            return [t, t + "/" + str(m), f"{t}/{m}/{b}"]

        train = defaultdict(list)
        for k in spec:
            if not k.startswith("train/"):
                continue
            arr = mids[k, "pooled"]
            for tag, m, x, offset in bins(k):
                for target in lookup(tag, m, x):
                    train[target] += [arr[offset]] * multiple(k)
            category = "D" if "/D/" in k else "L/" + str(spec[k]["L"])
            train[category] += [arr[0]] * multiple(k)
        table = {key: median(a) for key, a in train.items()}
        need(table == report[label]["parameters"], "training")
        estimates = defaultdict(dict)
        groups_err = defaultdict(list)
        for k in sorted(count):
            st = k.split("/")[1]
            fallback = False
            m2 = 0
            for role, m, x, off in bins(k):
                names = lookup(role, m, x)
                fallback |= names[-1] not in table
                m2 += next(table[n] for n in reversed(names) if n in table)
            label1 = "D" if st == "D" else "L/" + str(spec[k]["L"])
            est = estimates[k]
            est["M0"] = [table[st], False]
            est["M1"] = [table.get(label1, table[st]), label1 not in table]
            est["M2"] = [m2, fallback]
            if k.startswith("hold/"):
                real = mids[k, "pooled"][0]
                for name, (guess, fail) in est.items():
                    groups_err[name + st].extend([(abs(real - guess), real, fail, k)] * multiple(k))
        values = lines(results / (label + ".gz"))
        domain(label, (x[0] for x in values), estimates)
        for k, v in values:
            need(v == estimates[k], ("prediction", label, k))
        domain(label, report[label], ["totals", "parameters", "metrics"])
        domain("errors", report[label]["metrics"], groups_err)
        for metric, a in groups_err.items():
            r = report[label]["metrics"][metric]
            n = len(a)
            total = sum(t[0] for t in a)
            worst, key = max((t[0], t[3]) for t in a)
            need(
                r
                == dict(
                    n=n,
                    mae=total / n,
                    medape=median([e / y for e, y, _, _ in a]),
                    wape=total / sum(t[1] for t in a),
                    worst=key,
                    max_error=worst,
                    fallback=sum(t[2] for t in a) / n,
                ),
                metric,
            )
        totals = defaultdict(Counter)
        for cid, j, phase, k in refs:
            a = totals[cid]
            for alg, (estimate, _) in estimates[k].items():
                a[alg] += estimate
            for stamp in prices:
                a[stamp] += mids[k, stamp][0]
        need(totals == report[label]["totals"], "fixed sequences")
    for label, r in report["sequence"].items():
        seq = []
        for seed in SEEDS:
            seq += [t for k, t in dec(timing / f"seq-{seed}.json") if k == label]
        need(len(seq) == 15 and all(t > 0 for t in seq), "complete runs")
        f, p = label.split("-")
        actual = next(b["pooled"] for cid, b in totals.items() if cid.startswith(f + "-fixed-" + p))
        need(
            r
            == dict(
                sum=actual,
                delta=median(seq) - actual,
                block=[median(seq[i : i + 5]) for i in range(0, 15, 5)],
                quartiles=[at(seq, x) for x in (25, 50, 75, 95)],
            ),
            "paired measured cost",
        )
    for f, h in meta["sha256"].items():
        need(digest(timing / f) == h, f)
    return prices


def truth():
    return {r["id"]: r["tokens"] for r in lines(TRACE / "targets.jsonl.gz")}


def rows(positions):
    targets = truth()
    a = iter(positions)
    for t in lines(DATA / "work.jsonl.gz"):
        count = 0
        for m in t["members"]:
            y = m["prefix"]
            owner = m["id"]
            pred = {}
            for i, path in enumerate([[]] + m["paths"]):
                row = next(a, None)
                k = len(y) + len(path)
                target = targets[owner]
                frozen = target[k] if k < len(target) and y + path == target[:k] else None
                need(
                    row
                    and row[:7]
                    == ["work", t["case"], t["step"], owner, len(y), path, len(m["x"]) - 1 + i],
                    "padding or row identity",
                )
                need(
                    row[7] == row[8]
                    and 0 <= row[8] < 50277
                    and row[-1] == frozen
                    and frozen in (None, row[8]),
                    "greedy",
                )
                pred[tuple(path)] = row[7]
                count += 1
            path = ()
            accepted = 0
            while len(path) + len(y) < 12:
                parent = path
                path += (pred[path],)
                if path not in pred:
                    why = (
                        "correction"
                        if any(p[:-1] == parent for p in pred if p)
                        else "bonus"
                        if parent
                        else "ar"
                    )
                    break
                accepted += 1
                if not path[-1]:
                    why = "accepted"
                    break
            else:
                why = "accepted"
            need(
                (list(path), accepted, why) == (m["delivered"], m["accepted"], m["reason"]), "delivery"
            )
            need(y + list(path) == target[: len(y) + len(path)], "greedy path")
        need(count == t["L"], "effective rows")
    need(next(a, None) is None, "excess predictions")


def online(root, books, ticks=None):
    from itertools import groupby

    targets = truth()
    results = lines(root / "scenarios.jsonl.gz")
    scenario_domain(results, books, ticks is not None)
    for name, book in books.items():
        raw = root / name / "raw"
        d, v, scale = book["d"], book["v"], book["scale"]
        if ticks is not None:
            need((d, v, scale) == (ticks[name], 5000, 1000), "real price")
        else:
            a, b = map(int, name.split("-")[:2])
            need(
                (d, v) == (a * scale, b * scale) and book["first"] == (8 if name.endswith("F8") else 7),
                "anchor control",
            )
        need(digest(raw.parent / "input.json") == book["input_sha256"], "input")
        ledger = iter([json.loads(z) for z in (raw / "registrations.jsonl").read_bytes().splitlines()])
        outcome = {}
        with (raw / "events.jsonl").open() as f:
            for cid, log in groupby(map(json.loads, f), lambda e: e["case_id"]):
                stem, clause = cid.split("#")
                flow, model, policy = stem.split("-")[:3]
                goal, rule = clause.split("@")
                start = last = last_release = n = accepted = 0
                active = None
                stamps = defaultdict(list)
                actual = defaultdict(list)
                calls = Counter()
                for seq, e in enumerate(log, 1):
                    now = e["t_us"]
                    need(e["seq"] == seq and now >= last, "single clock")
                    last = now
                    who = e["request_id"]
                    if e["event"] == "start":
                        n += 1
                        cost = {"D": d, "V": v}[e["stage"]]
                        need(active is None and e["duration_us"] == cost, "double charging")
                        active = e["work_id"], now + cost
                        calls[e["stage"]] += 1
                        need(
                            next(ledger)
                            == dict(
                                case_id=cid, work_id=e["work_id"], seq=n, stage=e["stage"], t_us=now
                            ),
                            "registration",
                        )
                    elif e["event"] == "release":
                        need(active == (e["work_id"], now), "payment")
                        active = None
                        if e["stage"] == "V":
                            last_release = now
                    elif e["event"] == "commit":
                        need(now == last_release, "premature")
                        actual[who].extend(0 if s == "␃" else ord(s) - 983040 for s in e["tokens"])
                        stamps[who].extend([now] * len(e["tokens"]))
                    elif e["event"] == "accept":
                        accepted += 1
                need(not active and len(stamps) == 4, "drain")
                clause = (
                    [(14, 6)] * 4
                    if goal == "equal"
                    else [(book["first"], 4), (15, 9), (12, 5), (22, 8)]
                )
                late = {}
                response = []
                for i, s in enumerate("ABCD"):
                    who = flow + s
                    need(actual[who] == targets[who], "AR identity")
                    first, period = clause[i]
                    at = (0, 0, 6, 11)[i]
                    times = stamps[who]
                    response.append(times[-1] - at * scale)
                    for j, stamp in enumerate(times):
                        if stamp > scale * (at + first + j * period):
                            late.setdefault(who, j + 1)
                if rule != "deadline" and policy != "ar_single":
                    continue
                p = policy if rule == "deadline" else rule
                key = flow, goal, p
                need(key not in outcome, "duplicate policy")
                outcome[key] = dict(
                    late=late,
                    ok=sorted(set(stamps) - late.keys()),
                    mean=sum(response) / 4,
                    worst=max(response),
                    drain=last,
                    D=calls["D"],
                    V=calls["V"],
                    cost=calls["D"] * d + calls["V"] * v,
                    accepted=accepted,
                )
        need(next(ledger, None) is None, "work count")
        filtered = [s for s in results if s["grid"] == name]
        need(len(outcome) == len(filtered) == (112 if ticks else 56), "matrix")
        for rec in filtered:
            a = outcome[rec["flow"], rec["goal"], rec["policy"]]
            need(all(rec[k] == x for k, x in a.items()), "recomputed deadlines")
            deltas = {}
            for (flow, goal, p), other in outcome.items():
                if (flow, goal) == (rec["flow"], rec["goal"]) and p != rec["policy"]:
                    lhs, rhs = map(set, (a["ok"], other["ok"]))
                    deltas[p] = [sorted(lhs - rhs), sorted(rhs - lhs)]
            need(
                rec["vs"] == deltas and rec["win"] == all(len(x) > len(y) for x, y in deltas.values()),
                "strict",
            )
        for p, h in book["sha256"].items():
            need(digest(raw / p) == h, p)
    print(root.name, len(results), "scenarios, independent ticks, IDs, charges and arrivals")


def check(folder):
    rows(lines(DATA / "model/work.jsonl.gz"))
    ticks = independent(DATA / "timing", folder / "offline")
    for subset in ("pre", "priced"):
        src = folder / subset
        online(src, dec(src / "ledgers.json"), ticks if subset == "priced" else None)
    for name in ("offline", "pre", "priced"):
        for p in (DATA / name).iterdir():
            need(digest(p) == digest(folder / name / p.name), p.name)
    print("Independent checks verified. Recorded FP32 exceptions retained.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
