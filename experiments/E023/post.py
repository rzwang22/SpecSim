"""Offline analysis for fresh and frozen acquisition. No measured value enters the simulator."""

from collections import Counter, defaultdict
from functools import cache
from itertools import zip_longest
from fractions import Fraction as Q
from experiments.E013.work import dump, save
from experiments.E021.metrics import windows
from experiments.E021.past import wire
from experiments.E022.analysis import person
from .analysis import detail, mean, swap
from .entry import Table
from .route import simulate
from .population import mapping, fees
from .plan import ARMS
from .integrity import ROOT, sha, same, one, publish, identity
from .protocol import checked, FILE
from . import reader, oracle


@cache
def forecast(f, a):
    _, r, _ = simulate(f, f, "check-" + f + a, Table({f: a}))
    ev = r["events"]
    keys = [[u["step"], u["stage"], u["physical_key"]] for u in ev if u["event"] == "start"]
    choice = {u["step"]: u["winner"]["ids"] for u in ev if u["event"] == "select"}
    return keys, [choice.get(j) for j in range(1, keys[-1][0] + 1)]


def changes(r):
    x = r["body"]
    ref = {i: reader.inputs()[1][k] for i, k in mapping(x["flow"]).items()}
    changes = []
    seq = {i: [] for i in x["tokens"]}
    skip = 0

    def mark(tag, j, i, u, v):
        if u != v:
            changes.append([tag, j, i, u, v])

    for j, o in enumerate(x["rounds"], 1):
        live = list(filter(None, o["slots"]))
        if o["d"]:
            for i, row in zip(live, o["d"]["edges"], strict=True):
                n = len(seq[i])
                if n < len(ref[i]["draft"]) and seq[i] == ref[i]["tokens"][:n]:
                    for (word, p), e in zip(
                        row, sorted(ref[i]["draft"][n]["edges"], key=lambda e: e["rank"]), strict=True
                    ):
                        mark("id", j, i, word, e["id"])
                        mark("ppm", j, i, p, e["u"])
                        mark("q", j, i, p // 1000, e["u"] // 1000)
        for i, out, pred in zip(live, o["out"], o["v"]["pred"], strict=True):
            skip += len(pred) - len(out)
            for word in out:
                n = len(seq[i])
                gold = ref[i]["tokens"]
                if n < len(gold) and seq[i] == gold[:n]:
                    mark("visited", j, i, word, gold[n])
                seq[i].append(word)
    for i in sorted(seq):
        mark("output", 0, i, seq[i], ref[i]["tokens"])
    return skip, changes


def numeric(r, v):
    skip, errors = changes(r)
    same([skip, errors], [v["unvisited"], v["bad"]], "raw returns")
    base, path = forecast(r["category"], r["chosen"])
    for kind, x, y in [("key", r["keys"], base), ("selection", v["actions"], path)]:
        for j, (u, w) in enumerate(zip_longest(x, y), 1):
            if u != w:
                errors.append([kind, (u or w)[0] if kind == "key" else j, None, u, w])
    return skip, errors


def index(folder):
    meta = one(folder / "s1/launch.gz")
    return dict(
        revision=meta["revision"],
        tree=meta["tree"],
        sha256={str(p.relative_to(folder)): sha(p) for p in sorted(folder.rglob("*")) if p.is_file()},
    )


def distribution(xs):
    v = sorted(x for x in xs if x is not None)
    if not v:
        return dict(n=0, missing=len(xs))
    return dict(
        n=len(v),
        missing=len(xs) - len(v),
        mean=mean(v),
        p95=v[(95 * len(v) - 1) // 100],
        lo=v[0],
        hi=v[-1],
        negative=sum(x < 0 for x in v),
    )


def ranges(rows):
    return [distribution(list(l)) for l in zip(*rows, strict=True)]


def counts(seq):
    return [sum(v < 0 for v in seq), seq.count(0), sum(v > 0 for v in seq)]


def harms(rows):
    # Rows are matched by block, person and mirror half before grouping.
    def detail(rows):
        d = {"n": len(rows)}
        for k in ("wait", "ttft", "response"):
            gaps = [h[k] - alt[k] for uid, h, alt in rows]
            high = max(gaps)
            d[k] = dict(counts=counts(gaps), mean=mean(gaps), max=high, worst=rows[gaps.index(high)][0])
        for k in ("tiered", "equal"):
            new = [(h[k]["peak"], uid) for uid, h, p in rows if h[k]["late"] and not p[k]["late"]]
            rescue = sum(bool(p[k]["late"]) and not h[k]["late"] for uid, h, p in rows)
            d[k] = dict(
                new=len(new),
                rescue=rescue,
                worst_new=max(new, default=None),
                late=[sum(r[j][k]["late"] for r in rows) for j in [1, 2]],
                peak=[max(r[j][k]["peak"] for r in rows) for j in [1, 2]],
                change=counts([h[k]["late"] - p[k]["late"] for uid, h, p in rows]),
            )
        return d

    groups = defaultdict(list)
    for uid, roles in rows:
        for a in "ILR":
            for tag in [
                "all",
                uid[-2],
                uid[-1],
                "same" if roles[a][0] == roles["H"][0] else "different",
            ]:
                groups[a + "/" + tag].append((uid, roles["H"][1], roles[a][1]))
    return {k: detail(g) for k, g in groups.items()}


def physical(s, b, f, a, n, r, v, twin):
    by = r["body"]["rounds"]
    other, ref = twin
    matched = True
    for k, (j, stage, key) in enumerate(v["keys"]):
        row = by[j - 1]
        col = "d" if stage == "D1" else "v"
        u = row[col]["ns"]
        m = sum(bool(i) for i in row["slots"])
        width = u["head"] // m
        band = min(3, (width - 1) // 8)
        matched = matched and k < len(ref["keys"]) and v["keys"][k] == ref["keys"][k]
        if stage == "V":
            matched = matched and v["actions"][j - 1] == ref["actions"][j - 1]
        twin_ns = other["body"]["rounds"][j - 1][col]["ns"]["total"] if matched else None
        yield [
            s,
            b,
            f,
            a,
            n,
            j,
            stage,
            key,
            m,
            width,
            band,
            1994 if stage == "D1" else fees()[4 * (m - 1) + band],
            u["total"],
            u["forward"],
            u["read"],
            windows(r["forwards"][k]),
            twin_ns,
        ]


def spread(work, c):
    samekey = defaultdict(list)
    sizes = defaultdict(list)
    diffs = []
    delta = []
    flips = []
    slow = max(work, key=lambda w: w[12])
    ref = min(c[:2]) - c[2]
    for w in work:
        samekey[w[7]].append(w[12])
        sizes[str([w[6], w[8], w[9]])].append(w[12])
        if w[-1] is not None:
            ns = w[-1] - w[12]
            g = swap(c, w[3], ns)
            delta.append(g)
            if (g > 0, g < 0) != (ref > 0, ref < 0):
                flips.append([w, g])
            if w[4] == 0:
                diffs.append(ns)
    return dict(
        count=len(work),
        keys=len(samekey),
        repeat=sum(len(z) > 1 for z in samekey.values()),
        dispersion=distribution([max(t) - min(t) for t in samekey.values() if len(t) > 1]),
        shape={k: distribution(v) for k, v in sizes.items()},
        slow=slow,
        slow_forward=max(work, key=lambda w: w[13]),
        mirror_gap=distribution(diffs),
        no_twin=len(work) - len(delta),
        flips=len(flips),
        first=flips[:1],
        replacement=distribution(delta),
    )


def overlap(work):
    banks = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for s, b, f, a, n, j, stage, key, m, w, t, fee, ns, *_ in work:
        if a in "IL":
            banks[s, f, n, stage][a][key].append(ns)
    by = defaultdict(Counter)
    for (s, f, n, k), arms in banks.items():
        for key in sorted(set(arms["I"]) | set(arms["L"])):
            for i, l in zip_longest(arms["I"][key], arms["L"][key]):
                for p in (k, k + "/" + f):
                    if None in (i, l):
                        by[p]["unique_L" if i is None else "unique_I"] += 1
                        by[p]["unmatched"] += (l or 0) - (i or 0)
                    else:
                        by[p]["pairs"] += 1
                        by[p]["unequal"] += int(i != l)
                        by[p]["difference"] += l - i
    return {k: dict(v) for k, v in by.items()}


def tables(out, work, analysis):
    # All actions, including H/R, retain work-level observations. Show I/L causal paths separately.
    focus = {
        "8561",
        "8761",
        "7488",
        "8526",
        max(analysis["flows"], key=lambda f: analysis["flows"][f]["loss"]),
    }
    by = defaultdict(list)
    for w in work:
        if w[2] in focus and w[3] in "IL":
            by[w[2], w[3], w[5], w[6], w[7]].append(w[12])
    from .population import run

    with (out / "rounds.tsv").open("x") as fp:
        print(
            "flow arm round members prefix selected width band ticks commit D1_n D1_ns V_n V_ns V_key".replace(
                " ", "\t"
            ),
            file=fp,
        )
        for f in sorted(focus):
            for a in "IL":
                rule = "IT" if a == "I" else "L"
                x = run(f, rule, "explain")[1]
                keys = dict((j, key) for j, k, key in forecast(f, rule)[0] if k == "D1")
                for j, r in enumerate(x["rounds"], 1):
                    d = by[f, a, j, "D1", keys.get(j)]
                    v = by[f, a, j, "V", r["key"]]
                    print(
                        f,
                        a,
                        j,
                        *[r[k] for k in "members length chosen width band ticks commit".split()],
                        len(d),
                        mean(d) if d else "",
                        len(v),
                        mean(v) if v else "",
                        r["key"],
                        file=fp,
                        sep="\t",
                    )


def process(folder, plans, out):
    clocks = defaultdict(list)
    breakdown = defaultdict(list)
    steps = defaultdict(lambda: defaultdict(list))
    units = defaultdict(list)
    counts = Counter(dict.fromkeys("ppm q id selection key visited output".split(), 0))
    people, rows, matched, work, errors, order, blocks = [], [], [], [], [], [], []
    missed = 0
    for s in plans:
        for w in one(folder / f"s{s['session']}/launch.gz")["profile"]["empty"]:
            clocks["empty"].append(windows(w))
    pseq = [p for s in plans for p in s["blocks"]]
    records = [m.sessions(folder, plans, sha(FILE)) for m in (reader, oracle)]
    for p, (z, cpu), (alt, refs) in zip(pseq, *records, strict=True):
        b, s = z["seed"], z["session"]
        same(z, alt, "readers")
        blocks.append([s, b, z["attempt"], z["den"]])
        bank = {}
        prev = None
        for idx, (r, u, v) in enumerate(zip(z["runs"], cpu, refs, strict=True)):
            f, a, n = p["order"][idx]
            bank[f, a, n] = r, v
            same(u["keys"], v["keys"], "jobs")
            cost = v["cost"]
            same({k: u["cost"][k] for k in cost}, cost, "time")
            skip, bad = numeric(r, v)
            missed += skip
            for e in bad:
                counts[e[0]] += 1
                errors.append([s, b, f, a, n, *e])
            row = dict(identity("E023", s, p, idx, f, a, n), price=r["elapsed"])
            rows.append(row)
            order.append(
                [
                    s,
                    b,
                    idx,
                    idx // 8,
                    f,
                    a,
                    n,
                    idx % 4,
                    prev,
                    "seam" if idx % 8 == 4 else "within" if idx % 4 else "start",
                    cost,
                    r["window"],
                ]
            )
            prev = a
            clocks["stream"].append(windows(r["window"]))
            comp = dict(cost)
            for k in ("D1", "V"):
                steps[f, a][k].append(cost[k])
                comp[k + "_calls"] = 0
            steps[f, a]["other"].append(cost["T"] - cost["D1"] - cost["V"])
            for (_, k, _), win in zip(r["keys"], r["forwards"], strict=True):
                clocks[k].append(windows(win))
                comp[k + "_calls"] += 1
            for group in ("all", f):
                breakdown[group + "/" + a].append(comp)
        for (f, a, n), (r, v) in bank.items():
            work.extend(physical(s, b, f, a, n, r, v, bank[f, a, 1 - n]))
            if a == "H":
                units[f].append(Q(z["den"], 5000))
                matches = []
                for role in "HR":
                    x, obs = bank[f, role, n]
                    act = "L" if x["chosen"] == "L" else "I"
                    y, fix = bank[f, act, n]
                    matches.append(
                        [
                            role,
                            act,
                            x["elapsed"],
                            y["elapsed"],
                            x["elapsed"] - y["elapsed"],
                            obs["keys"] == fix["keys"],
                            obs["actions"] == fix["actions"],
                        ]
                    )
                matched.append([s, b, f, n, *matches])
                for i, origin in mapping(f).items():
                    people.append(
                        [
                            [s, b, f, n, i, origin],
                            {j: [p["tables"][j][f], person(bank[f, j, n][0]["body"], i)] for j in ARMS},
                        ]
                    )
    analysis = detail(rows, units, steps, counts)
    status = analysis["main"]["status"]
    clocks = {k: ranges(v) for k, v in clocks.items()}
    harm = harms(people)
    summary = dict(
        status=status,
        numeric=dict(counts),
        ignored=missed,
        first=errors[:1],
        blocks=blocks,
        performance=analysis if status == "complete" else None,
        clocks=clocks,
        physical=spread(work, analysis["main"]["C"]) if status == "complete" else None,
        shared=overlap(work),
        harm={a: harm[a + "/all"] for a in "ILR"},
        parts={
            k: {field: mean(v[field] for v in items) for field in items[0]}
            for k, items in breakdown.items()
        },
    )
    if status == "complete":
        tables(out, work, analysis)
    for k, data in dict(
        prices=rows,
        requests=people,
        matched=matched,
        work=work,
        order=order,
        errors=errors,
        individual=sorted(harm.items()),
    ).items():
        save(out / (k + ".gz"), (wire(v) for v in data))
    result = wire(summary)
    dump(out / "summary.json", result)
    return result


def post(folder, out, inspect, archive=False):
    def derive(tmp):
        plans = checked()
        if archive:
            from experiments.evidence import decode

            same(index(folder), decode((ROOT / "acquisition.json").read_bytes()), "raw digests")
        return process(folder, plans, tmp)

    return publish(out, derive, inspect)
