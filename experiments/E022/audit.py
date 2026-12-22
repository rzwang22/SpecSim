"""Offline input reference. Run with python -S. No executor, production metrics or replay."""

from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import combinations, zip_longest
from statistics import mean
from functools import cache
from pathlib import Path
import subprocess, sys
from .format import N, ROOT, HERE, sha, one, read, decode, same, require
from .independent import independent, expect
from . import oracle

CAPTURE = "56fe005d959fe14b10ef38fa2e057518cde60bb3"
TREE = "77e15421e884aeebc350980950673638e32c9f92"
RECEIPT = "9654fbc39580699f360c1c7c277c053690658743"
PLAN = HERE / "plan.json"


def at(revision, p):
    return subprocess.check_output(["git", "show", revision + ":" + str(p)])


def schedule_check(p):
    same(p, independent(), "routing, seeds and balance")


def observed(folder, formal):
    if formal:
        p = ROOT / "acquisition.json"
        original = at(RECEIPT, p)
        require(p.read_bytes() == original, "acquisition anchor")
        files = {str(k.relative_to(folder)): sha(k) for k in folder.glob("**/*") if k.is_file()}
        same(decode(original), dict(sha256=files, revision=CAPTURE, tree=TREE), "CPU archive")
    yield from oracle.sessions(folder, independent(), sha(PLAN))


def as_text(x):
    if isinstance(x, F):
        return str(x)
    if isinstance(x, list):
        return [as_text(t) for t in x]
    if isinstance(x, dict):
        return {k: as_text(v) for k, v in x.items()}
    return x


def contrast(j, eq, k, d, totals):
    return dict(
        J=j,
        J_same=eq,
        J_diff=j - eq,
        K=k,
        D=d,
        J_K=j - k,
        K_D=k - d,
        support=min(j, j - eq - abs(eq), k, d) > 0,
        C=totals,
        relative=j / totals["Q"] if totals["Q"] else None,
    )


def review(table, s, comparable):
    if not comparable:
        require(
            s["status"] != "complete" and not any(k in s for k in ("J", "support", "G")),
            "unsupported equivalence",
        )
        return []
    header, *rows = table.splitlines()
    require(header == "session\tblock\tk\tflow\th\tq\tI\tL\tH\tQ\tQ-H\tL-I" and len(rows) == 448, "TSV")
    source = iter(rows)
    derived = []
    cuts = defaultdict(list)
    for session in independent():
        for p in session["blocks"]:
            b = p["seed"]
            h, q = (set(f for f in N if p["tables"][a][f] == "L") for a in "HQ")
            k = len(h - q)
            group = defaultdict(list)
            cost = {}
            for f in N:
                lead = [session["session"], b, k, f, p["tables"]["H"][f], p["tables"]["Q"][f]]
                cols = next(source).split("\t")
                require(len(cols) == 12 and cols[:6] == list(map(str, lead)), f"{b}/{f} binding")
                a, l, y, x = map(F, cols[6:10])
                same(cols[6:], [str(v) for v in (a, l, y, x, x - y, l - a)], "paired deltas")
                require(
                    min(a, l, y, x) >= 0 and all((2 * z).denominator == 1 for z in [a, l, y, x]), "ns"
                )
                cost[f] = dict(zip("ILHQ", [a, l, y, x]))
                tag = lead[4] + "/" + lead[5]
                group[tag].append(x - y)
                cuts[tag].append(x - y)
            c = {a: sum(row[a] for row in cost.values()) for a in "ILHQ"}

            def price(key):
                return sum(v["L" if f in key else "I"] for f, v in cost.items())

            finite = [price(g) for g in combinations(N, 3)]
            j = c["Q"] - c["H"]
            eq = sum(group.get("L/L", []) + group.get("IT/IT", []), F(0))
            diff = {f: v["Q"] - v["H"] for f, v in cost.items()}
            v = contrast(j, eq, price(q) - price(h), mean(finite) - price(h), c)
            if not k:
                require(j == eq, "empty unequal group")
                v["J_diff"] = 0  # empty sums are JSON integers, otherwise rational strings
            v.update(
                b=b,
                session=session["session"],
                k=k,
                M_Q=price(q),
                M_H=price(h),
                flow=diff,
                direction={t: [len(z), sum(z)] for t, z in group.items()},
            )
            derived.append(v)
    c = {a: mean(t["C"][a] for t in derived) for a in "ILHQ"}
    j, eq, k, d = [mean(t[a] for t in derived) for a in ("J", "J_same", "K", "D")]
    g = min(c["L"], c["I"]) - c["H"]
    w = mean(min(t["C"]["I"], t["C"]["L"]) - t["C"]["H"] for t in derived)
    a = [v["J"] for v in derived]
    sessions = [mean(t["J"] for t in derived if t["session"] == i) for i in range(1, 8)]
    alt = [mean(t["J"] for t in derived if t["session"] != i) for i in range(1, 8)]
    post = contrast(j, eq, k, d, c)
    post.update(
        status="complete",
        G=g,
        fixed=[x for x in "IL" if c[x] == g + c["H"]],
        block_best=w,
        bias=g - w,
        sessions=sessions,
        consistent=all(v > 0 for v in sessions) or all(v < 0 for v in sessions),
        wins=[sum(x > 0 for x in a), sum(x == 0 for x in a), sum(x < 0 for x in a)],
        minimum=min(a),
        worst=[r["b"] for r in derived if r["J"] == min(a)],
        omit_session=alt,
        omit_flow={
            f: mean(sum(amt for g, amt in t["flow"].items() if f != g) for t in derived) for f in N
        },
        same_unit=mean(cuts["IT/IT"] + cuts["L/L"]),
        diff_unit=mean(cuts["IT/L"] + cuts["L/IT"]),
        directions={t: dict(n=len(z), contribution=sum(z) / 56, unit=mean(z)) for t, z in cuts.items()},
    )
    for key, value in post.items():
        same(s.get(key), as_text(value), "summary." + key)
    return derived


def tally(gaps):
    return [sum(x < 0 for x in gaps), sum(x == 0 for x in gaps), sum(x > 0 for x in gaps)]


def harm(rows, reported):
    persons = {}
    identities = {}
    for a in "ILQ":
        groups = defaultdict(dict)
        for name, row in rows:
            _, i, _ = name
            h = row["H"]
            y = row[a]
            for tag in ("all", i, "diff" if h[0] != y[0] else "same"):
                groups[tag][tuple(name)] = (h[1], y[1])
        require(len(groups["all"]) == 3584 and len(groups) == 35, "matched requests")
        by = identities[a] = {}
        for key, pairs in groups.items():
            p = persons[a + "/" + key] = dict(n=len(pairs))
            for m in ["wait", "response", "ttft"]:
                gaps = {uid: F(x[m]) - F(y[m]) for uid, (x, y) in pairs.items()}
                worst = max(gaps, key=gaps.get)
                p[m] = dict(
                    max=gaps[worst],
                    mean=mean(gaps.values()),
                    counts=tally(list(gaps.values())),
                    worst=list(worst),
                )
            for test in ("tiered", "equal"):
                late = [[x[test]["late"], y[test]["late"]] for x, y in pairs.values()]
                added = [
                    (F(x[test]["peak"]), list(uid))
                    for uid, (x, y) in pairs.items()
                    if x[test]["first"] and not y[test]["first"]
                ]
                p[test] = dict(
                    new=len(added),
                    rescue=sum(u == 0 and v > 0 for u, v in late),
                    change=tally([u - v for u, v in late]),
                    late=list(map(sum, zip(*late))),
                    peak=[max(F(z[j][test]["peak"]) for z in pairs.values()) or 0 for j in (0, 1)],
                    worst_new=list(max(added)) if added else None,
                )
        ids = [f + x for f in N for x in "ABCD"]
        for t in ("tiered", "equal"):
            by[t] = {k: [i for i in ids if persons[a + "/" + i][t][k]] for k in ("new", "rescue")}
        for m in ("wait", "response", "ttft"):
            by[m] = tally([persons[a + "/" + i][m]["mean"] for i in ids])
    target = as_text(dict(occurrences=persons, unique=identities))
    same(reported, target, "paired request harm")


def elapsed(x, i):
    idx = "ABCD".index(i[3])

    def stamp(t):
        return F(5000 * (t - x["origin"]) - (0, 0, 6000, 11000)[idx] * x["den"], x["den"])

    seq = [stamp(t) for t in x["delivery"][i]]
    v = dict(wait=stamp(x["admit"][i]), delivery=seq, ttft=seq[0], response=seq[-1])
    for name, (start, period) in zip(
        ("equal", "tiered"),
        [(14000, 6000), [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)][idx]],
    ):
        late = {j + 1: t - start - period * j for j, t in enumerate(seq) if t > start + j * period}
        v[name] = dict(
            first=min(late, default=None), late=len(late), peak=max(late.values(), default=0)
        )
    return as_text(v)


def window(t):
    a, b, c, d, e, f = t
    x = None if b is None else e - b
    y = None if c is None else d - c
    return [f - a, x, y, None if x is None else f - a - x, None if x is None or y is None else y - x]


@cache
def control(f, rule):
    _, ref = expect(f, rule, "baseline-" + f + "-" + rule)
    jobs = []
    choices = {}
    for row in ref["events"]:
        if row["event"] == "start":
            jobs.append([row["step"], row["stage"], row["physical_key"]])
        if row["event"] == "select":
            choices[row["step"]] = row["winner"]["ids"]
    return jobs, [choices.get(i) for i in range(1, 1 + jobs[-1][0])]


def stats(samples):
    vals = sorted(t for t in samples if t is not None)
    r = dict(n=len(vals), missing=len(samples) - len(vals))
    if vals:
        r.update(
            negative=sum(1 for t in vals if t < 0),
            lo=min(vals),
            hi=max(vals),
            mean=str(F(sum(vals), len(vals))),
            p95=vals[(len(vals) * 19 + 19) // 20 - 1],
        )
    return r


def summary(groups):
    return {
        name: dict(n=len(items), **{k: str(F(sum(x[k] for x in items), len(items))) for k in items[0]})
        for name, items in groups.items()
    }


def sequence(path):
    import gzip

    with gzip.open(path, "rb") as f:
        for line in f:
            yield decode(line)


def audit(folder, out, formal=True):
    schedule_check(read(HERE / "schedule.gz"))

    def obj(key):
        return decode((out / (key + ".json")).read_bytes())

    header = obj("summary")
    pairs = (out / "paired.tsv").read_text()
    entries = review(pairs, header, True)
    lines = iter(pairs.splitlines()[1:])
    clocks = defaultdict(list)
    counters = Counter(dict.fromkeys(("ppm", "q", "id", "output", "visited", "key", "selection"), 0))
    by_order = defaultdict(list)
    groups = defaultdict(list)
    path = defaultdict(list)
    matches = Counter()
    diag = []
    requests = []
    ncalls = ignored = 0
    workers = sequence(out / "work.gz")
    mirrors = sequence(out / "mirror.gz")
    paired = sequence(out / "matched.gz")
    flips = []
    local = []
    shifts = []
    first_slow = None
    main = F(header["J"])
    missing = 0
    for s in range(1, 8):
        for ticks in one(folder / f"s{s}/launch.gz")["profile"]["empty"]:
            clocks["empty"].append(window(ticks))
    for (z, vv), row in zip(observed(folder, formal), entries, strict=True):
        b, s = z["seed"], z["session"]
        row.update(den=z["den"], attempt=z["attempt"])
        times = defaultdict(dict)
        prev = "start"
        for idx, (r, v) in enumerate(zip(z["runs"], vv, strict=True)):
            f, a, n = r["category"], r["arm"], r["body"]["rep"]
            times[f][a, n] = idx, r, v
            ignored += v["unvisited"]
            expected, choice = control(f, r["chosen"])
            bad = v["bad"][:]
            for tag, x, y in [("key", v["keys"], expected), ("selection", v["actions"], choice)]:
                for step, (act, ref) in enumerate(zip_longest(x, y), 1):
                    if act != ref:
                        bad.append(
                            [tag, step if tag == "selection" else (act or ref)[0], None, act, ref]
                        )
            for item in bad:
                counters[item[0]] += 1
                diag.append([b, f, a, n, *item])
            receipt = v["cost"].copy()
            clocks["stream"].append(window(r["window"]))
            for stage in ("D1", "V"):
                receipt["heads_" + stage] = receipt["calls_" + stage] = 0
            for (j, stage, key), w in zip(v["keys"], r["forwards"], strict=True):
                ncalls += 1
                job = r["body"]["rounds"][j - 1]["v" if stage == "V" else "d"]["ns"]
                receipt["heads_" + stage] += job["head"]
                receipt["calls_" + stage] += 1
                same(
                    next(workers),
                    [b, f, row["k"], a, n, j, stage, key, job["head"], job["total"]],
                    "work",
                )
                clocks[stage].append(window(w))
            for group in (f, "global", "k" + str(row["k"]), f"s{s}" + f):
                groups[group + "/" + a].append(receipt)
            label = {0: "boundary", 4: "mirror"}.get(idx % 8, "within")
            for tag in [
                label,
                "half/" + str(n),
                "position/" + str(idx % 4),
                "previous/" + prev,
                "stream/" + str(idx // 8),
            ]:
                by_order[a + "/" + tag].append(receipt["T"])
            prev = a
        for f, items in times.items():
            for (a, n), (idx, r, v) in items.items():
                _, twin, y = items[a, 1 - n]
                common = True
                for g, (j, stage, key) in enumerate(v["keys"]):
                    common = (
                        common
                        and g < len(y["keys"])
                        and y["keys"][g] == [j, stage, key]
                        and v["actions"][: j - 1] == y["actions"][: j - 1]
                    )

                    def duration(run):
                        return run["body"]["rounds"][j - 1]["v" if stage == "V" else "d"]["ns"]["total"]

                    u = duration(r)
                    other = duration(twin) if common else None
                    offset = (
                        (F(u - other, 2) if a == "H" else F(other - u, 2) if a == "Q" else F(0))
                        if common
                        else None
                    )
                    changed = row["J"] + offset if common else None
                    trial = [
                        b,
                        f,
                        a,
                        n,
                        j,
                        stage,
                        key,
                        u,
                        other,
                        window(r["forwards"][g]),
                        offset,
                        changed,
                    ]
                    same(next(mirrors), as_text(trial), "replacement")
                    if not first_slow or u > first_slow[7]:
                        first_slow = trial
                    if common:
                        shifts.append(main + offset / 56)

                        def side(n):
                            return (n > 0) - (n < 0)

                        if side(shifts[-1]) != side(main):
                            flips.append(trial)
                        if side(row["J"]) != side(changed):
                            local.append(trial)
                    else:
                        missing += 1
        for f in N:
            bank = times[f]
            totals = [F(sum(bank[a, n][2]["cost"]["T"] for n in [0, 1]), 2) for a in "ILHQ"]
            same(next(lines).split("\t")[6:10], list(map(str, totals)), "real independent executions")
            for n in (0, 1):
                for i in (f + t for t in "ABCD"):
                    requests.append(
                        [
                            [b, i, n],
                            {
                                a: [bank[a, n][1]["chosen"], elapsed(bank[a, n][1]["body"], i)]
                                for a in "ILHQ"
                            },
                        ]
                    )
                ix, q, u = bank["Q", n]
                _, h, v = bank["H", n]
                tag = "same" if q["chosen"] == h["chosen"] else "diff"
                matches[tag] += 1
                changed = []
                for name, x, y in [
                    ("selection", u["actions"], v["actions"]),
                    ("keys", u["keys"], v["keys"]),
                    ("tokens", q["body"]["tokens"], h["body"]["tokens"]),
                ]:
                    matches[tag + "_" + name] += int(x != y)
                    if x != y:
                        changed.append(name)
                dif = {k: u["cost"][k] - v["cost"][k] for k in u["cost"]}
                path[tag + ("/changed" if changed else "/identical")].append(dif)
                same(next(paired), [b, f, n, h["chosen"], q["chosen"], changed, dif], "paired")
                for code in (tag, f"half/{n}", f"order/{ix % 4}", f"stream/{ix // 8}"):
                    by_order["Q-H/" + code].append(dif["T"])
    require(all(next(g, None) is None for g in (workers, mirrors, paired, lines)), "extra entries")
    same(obj("cost"), dict(groups=summary(groups), aligned=summary(path)), "cost")
    same(obj("clocks"), {k: [stats(list(q)) for q in zip(*w)] for k, w in clocks.items()}, "clocks")
    same(obj("order"), {k: stats(v) for k, v in by_order.items()}, "positions")
    same(obj("blocks"), as_text(entries), "blocks")
    same(read(out / "deviations.gz"), diag, "deviations")
    for observed_row, gold in zip(sequence(out / "requests.gz"), requests, strict=True):
        same(observed_row, gold, "request " + str(gold[0]))
    harm(requests, obj("harm"))
    require(not (counters["output"] or counters["visited"]), "incomparable")
    extra = dict(
        counts=dict(counters),
        unvisited=ignored,
        first=diag[:1],
        pairs=dict(matches),
        forwards=ncalls,
        changed=bool(counters["selection"] or counters["key"]),
        sensitivity=dict(
            missing=missing,
            replacement=[min(shifts), max(shifts)] if shifts else None,
            flips=len(flips),
            first=next(iter(flips), None),
            block_flips=len(local),
            block_first=next(iter(local), None),
            slowest=first_slow,
        ),
    )
    for k, v in extra.items():
        same(header[k], as_text(v), k)
    print(
        "independent CPU",
        len(entries),
        len(requests) * 4,
        ncalls,
        "J",
        main,
        "G",
        header["G"],
        dict(counters),
        flush=True,
    )


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]), "--new" not in sys.argv[3:])
