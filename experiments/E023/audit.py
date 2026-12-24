"""Independent stdlib reference. No production loop, policy, scheduler, score or statistics imports."""

from collections import Counter, defaultdict
from fractions import Fraction as F
from pathlib import Path
from functools import cache
from hashlib import sha256
from itertools import zip_longest
import subprocess, sys

from .integrity import ROOT, HERE, BASE, check, same, exact, one, digest, decode, sha, Fault
from .order import independent, selected
from .reference import sources, derive_case, explain
from .oracle import sessions

PRE = "afcb91bac418021be0b4f789addeb3cb94d585c2"
TREE = "8454a45218586a8f492c811a8e9add048de18d9c"
COLLECTION = "c0b28faee1235f380c21fadc22a133eb63341e08"
ARMS = "ILHR"


def git(*args):
    return subprocess.check_output(["git", *map(str, args)])


def verify_objects():
    for a, b in ((BASE, PRE), (PRE, COLLECTION), (COLLECTION, "HEAD")):
        git("merge-base", "--is-ancestor", a, b)
    for commit, tree in [(BASE, "e4b7e9f9106fabf2b2b5ef5a4b42ec9ac34a8d86"), (PRE, TREE)]:
        check(git("rev-parse", commit + "^{tree}").decode().strip() == tree, commit)
    for sub in (HERE, ROOT, Path("docs/tasks/SpecSim-E023.md"), Path("docs/design/E023.md")):
        for name in git("ls-tree", "-r", "--name-only", COLLECTION, sub).decode().splitlines():
            gold = git("show", COLLECTION + ":" + name)
            if name == "results/E023/red.txt":
                gold += b"d 51338cf5b40bfa68f839a53ba1392dbae0d65ef0\n"
            check(Path(name).read_bytes() == gold, name)
    spec = decode(git("show", PRE + ":" + str(HERE / "plan.json")))
    same(spec, decode((HERE / "plan.json").read_bytes()), "frozen contract")
    for name, h in spec["freeze"].items():
        check(sha(Path(name)) == h == sha256(git("show", PRE + ":" + name)).hexdigest(), name)
    history = decode(git("show", BASE + ":results/E022/delivery.json"))
    check(
        len(history["sha256"]) == 170 and all(sha(Path(k)) == h for k, h in history["sha256"].items()),
        "inherited",
    )
    check(
        not git(
            "diff",
            "--name-only",
            BASE,
            "HEAD",
            "--",
            ".",
            ":!experiments/E023",
            ":!results/E023",
            ":!tests/test_e023_*.py",
            ":!docs/tasks/SpecSim-E023.md",
            ":!docs/design/E023*.md",
            ":!reports/E023.md",
        ),
        "scope",
    )
    idx = decode(git("show", COLLECTION + ":results/E023/acquisition.json"))
    paths = ROOT / "cpu"
    files = {str(p.relative_to(paths)): sha(p) for p in paths.rglob("*") if p.is_file()}
    same(idx, dict(revision=PRE, tree=TREE, sha256=files), "recorded file set")
    same([one(p)["tree"] for p in sorted(paths.glob("s*/launch.gz"))], [TREE] * 8, "tree")
    same([one(p)["revision"] for p in sorted(paths.glob("s*/launch.gz"))], [PRE] * 8, "revision")
    return spec


def text(x):
    if isinstance(x, dict):
        return {str(k): text(v) for k, v in x.items()}
    if isinstance(x, (tuple, list)):
        return list(map(text, x))
    return str(x) if isinstance(x, F) else x


def timing(x, i):
    offset, deadline, step = {
        "A": (0, 7000, 4000),
        "B": (0, 15000, 9000),
        "C": (6000, 12000, 5000),
        "D": (11000, 22000, 8000),
    }[i[-1]]
    origin = x["origin"] * 5000 + x["den"] * offset
    times = [F(v * 5000 - origin, x["den"]) for v in x["delivery"][i]]
    z = dict(
        delivery=times,
        wait=F(x["admit"][i] * 5000 - origin, x["den"]),
        ttft=times[0],
        response=times[-1],
    )
    for key, d, p in (("tiered", deadline, step), ("equal", 14000, 6000)):
        expired = {j: t - d - p * (j - 1) for j, t in enumerate(times, 1) if t > d + p * (j - 1)}
        z[key] = dict(
            first=min(expired, default=None), peak=max(expired.values(), default=0), late=len(expired)
        )
    return text(z)


def avg(vals):
    vals = list(vals)
    return F(sum(vals), len(vals))


def sign(x):
    return int(x > 0) - int(x < 0)


def estimate(rows, h, groups):
    # Account for winners by accumulating fixed penalties independently by group.
    i, l, p, r = [sum(v[j] for v in rows.values()) for j in range(4)]
    best = min(i, l)
    chosen = other = regret = F(0)
    buckets = Counter()
    for f, (x, y, _, _) in rows.items():
        m, n = (x, y) if h[f] == "IT" else (y, x)
        chosen += m
        other += n
        regret += max(m - n, 0)
        buckets[groups[f]] += y - x
    count = i + sum(min(v, 0) for v in buckets.values())
    g = best - p
    return dict(
        C=[i, l, p, r],
        I_H=i - p,
        L_H=l - p,
        R_H=r - p,
        G=g,
        J=(r - p) / 2,
        G_count=count - p,
        relative=g / best if best else None,
        fixed=[a for a, v in zip("IL", [i, l]) if v <= best],
        bias=F(0),
        within=g,
        D=(other - chosen) / 2,
        M_H=chosen,
        M_R=other,
        G_comb=best - chosen,
        H_residual=p - chosen,
        R_residual=r - other,
        regret=regret,
        n=len(rows),
        L=sum(h[f] == "L" for f in rows),
    )


@cache
def layout():
    h = independent()[0]["blocks"][0]["tables"]["H"]
    info = selected()
    groups = {f: tuple(z[u][v] for u in ("IT", "L") for v in ("d", "v")) for f, z in info.items()}
    return h, groups


def estimates(rows, units=None, parts=None, errs=None):
    h, g = layout()
    info = selected()
    obs = defaultdict(list)
    spans = set()
    for x in rows:
        key = (x["session"], x["mirror"], x["flow"], x["role"])
        check(key not in spans and type(x["price"]) is int and x["price"] >= 0, "price space")
        spans.add(key)
        obs[key[2:]].append((key[0], key[1], x["price"]))
    check(
        len(spans) == 5888
        and all(1 <= s <= 8 and n in (0, 1) and f in h and a in tuple(ARMS) for s, n, f, a in spans),
        "domain",
    )

    def partition(s=None, n=None, drop=None):
        return {
            f: [
                avg(
                    t
                    for k, u, t in obs[f, a]
                    if (not s or k == s) and k != drop and (n is None or n == u)
                )
                for a in ARMS
            ]
            for f in h
        }

    def summary(x):
        return estimate(x, h, g)

    full = partition()

    def restrict(fs):
        return summary({f: full[f] for f in fs})

    stage = {s: summary(partition(s=s)) for s in range(1, 9)}
    result = summary(full)
    result["within"] = avg(x["G"] for x in stage.values())
    result["bias"] = result["G"] - result["within"]
    errors = errs or {}
    result["status"] = "complete"
    result["increment"] = min(result[k] for k in ["J", "G_count", "G", "D", "G_comb"]) > 0 and not any(
        v and k != "ppm" for k, v in errors.items()
    )
    flows = {}
    for f, (i, l, u, r) in full.items():
        diff = l - i
        p = info[f]["L"]["t"] - info[f]["IT"]["t"]
        y, z = (i, l) if h[f] == "IT" else (l, i)
        loss = y - min(i, l)
        flows[f] = dict(
            C=full[f],
            P=p,
            H=h[f],
            loss=loss,
            actual=diff,
            sign=sign(diff),
            result="tie" if i == l else "miss" if loss else "hit",
            residual=u - y,
            opposite=r - z,
        )
        if units:
            flows[f]["error_ns"] = diff - p * avg(units[f])
    count = {}
    for label in set(g.values()):
        ids = sorted(f for f in g if g[f] == label)
        count[str(label)] = dict(restrict(ids), flows=ids, p=sum(flows[f]["P"] for f in ids))
    out = dict(
        main=result,
        flows=flows,
        counts=count,
        hits=dict(Counter(v["result"] for v in flows.values())),
        sessions=stage,
        halves={n: summary(partition(n=n)) for n in (0, 1)},
        split={str([s, n]): summary(partition(s, n)) for s in stage for n in (0, 1)},
        all_positive=min(x["G"] for x in stage.values()) > 0,
        contributions={k: restrict([f for f, u in h.items() if u == k]) for k in ["L", "IT"]},
        omit_session={s: summary(partition(drop=s)) for s in stage},
        omit_flow={f: restrict(h.keys() - {f}) for f in h},
        omit_source={},
        mixed={},
    )
    for a in range(1, 9):
        for k in "ABCD":
            src = f"N0{a}{k}"
            remain = [f for f in h if src not in sources(f).values()]
            out["omit_source"][src] = dict(restrict(remain), exposure=len(h) - len(remain))
    for k in ["length", "padding", "single"]:
        strata = defaultdict(list)
        for f in h:
            extra = []
            for a in ["IT", "L"]:
                v = info[f][a]
                extra.append(v["heads"] - v["selected"] - v["length"] if k == "padding" else v[k])
            strata[str((*g[f], *extra))].append(f)
        out["mixed"][k] = {q: sorted(v) for q, v in strata.items() if {"IT", "L"} == {h[f] for f in v}}
    if parts:
        shifts = {}
        for tag in ("P", "D1", "V", "other", "D1+V", "D1+V+other"):
            bill = {f: [] for f in h}
            for f in h:
                for a in ARMS:
                    rule = independent()[0]["blocks"][0]["tables"][a][f]
                    costs = info[f][rule]
                    factor = avg(units[f])
                    d, v = costs["d_fee"] * factor, costs["v_fee"] * factor
                    d1, v1 = [avg(parts[f, a, k]) for k in ("D1", "V")]
                    bill[f].append(
                        (d1 if "D1" in tag else d)
                        + (v1 if "V" in tag else v)
                        + (full[f][ARMS.index(a)] - d1 - v1 if "other" in tag else 0)
                    )
            shifts[tag] = dict(summary(bill), deltas={f: l - i for f, (i, l, *_) in bill.items()})
        out["shifts"] = shifts
    return text(out)


def verify_measures(result, ref):
    if "shifts" not in ref:
        # Partial input for the independent pooled-identity unit test.
        result = {k: v for k, v in result.items() if k != "shifts"}
        result["flows"] = {
            f: {k: x for k, x in row.items() if k != "error_ns"} for f, row in result["flows"].items()
        }
    for key in ref:
        same(result.get(key), ref[key], key)
    check(result.keys() == ref.keys(), "statistic fields")


@cache
def expected(f, a):
    x, m = derive_case(f, a, "strict")
    actions = {e["step"]: e["winner"]["ids"] for e in m["events"] if e["event"] == "select"}
    keys = [[e["step"], e["stage"], e["physical_key"]] for e in m["events"] if e["event"] == "start"]
    return keys, [actions.get(j) for j in range(1, 1 + x["jobs"]["V"])], explain(m, x)["rounds"]


def windows(t):
    w, u, v = [None if x is None else y - x for x, y in zip(t[:3], reversed(t[3:]))]
    return [w, u, v, w - u if u != None else None, v - u if u != None and v != None else None]


def spread(values):
    valid = sorted(v for v in values if v != None)
    if not valid:
        return dict(n=0, missing=len(values))
    n = len(valid)
    return dict(
        n=n,
        missing=len(values) - n,
        lo=min(valid),
        hi=max(valid),
        mean=avg(valid),
        negative=sum(x < 0 for x in valid),
        p95=valid[(n * 19 + 19) // 20 - 1],
    )


def people_summary(requests):
    parts = defaultdict(list)
    for uid, row in requests:
        h, y = row["H"]
        for a in ("I", "L", "R"):
            act, r = row[a]
            for key in [uid[4], uid[5], "all", "different" if h != act else "same"]:
                parts[a + "/" + key].append((uid, y, r))

    def diff(vals):
        c = Counter(sign(v) for v in vals)
        return [c[i] for i in (-1, 0, 1)]

    result = {}
    for label, seq in parts.items():
        stats = dict(n=len(seq))
        for metric in ("wait", "ttft", "response"):
            changes = [F(y[metric]) - F(r[metric]) for uid, y, r in seq]
            j = max(range(len(seq)), key=changes.__getitem__)
            stats[metric] = dict(
                mean=avg(changes), worst=seq[j][0], max=changes[j], counts=diff(changes)
            )
        for t in ("equal", "tiered"):
            pairs = [(y[t], r[t]) for _, y, r in seq]
            new = [
                (F(p["peak"]), seq[j][0])
                for j, (p, q) in enumerate(pairs)
                if p["first"] and not q["first"]
            ]
            rescue = sum(1 for p, q in pairs if q["first"] and not p["first"])
            peak = [max(col, key=lambda v: F(v["peak"]))["peak"] for col in zip(*pairs)]
            stats[t] = dict(
                new=len(new),
                worst_new=max(new, default=None),
                rescue=rescue,
                peak=peak,
                late=[sum(v["late"] for v in col) for col in zip(*pairs)],
                change=diff([p["late"] - q["late"] for p, q in pairs]),
            )
        result[label] = text(stats)
    return result


def network_summary(work, c):
    bykey = defaultdict(list)
    shape = defaultdict(list)
    shared = defaultdict(lambda: defaultdict(list))
    balance = defaultdict(Counter)
    changes = []
    flips = []
    gaps = []
    for w in work:
        s, b, f, a, n, j, k, key, m, width, _, _, t, *_ = w
        bykey[key].append(t)
        shape[str([k, m, width])].append(t)
        if a in "IL":
            shared[s, f, n, k, key][a].append(t)
        if w[-1] != None:
            amounts = [F(v) * 16 for v in c]
            amounts[ARMS.index(a)] += w[-1] - t
            result = (min(amounts[:2]) - amounts[2]) / 16
            changes.append(result)
            if sign(result) != sign(min(c[:2]) - c[2]):
                flips.append([w, result])
            if not n:
                gaps.append(w[-1] - t)
    for (s, f, n, k, key), pairs in shared.items():
        x, y = pairs["I"], pairs["L"]
        m = min(len(x), len(y))
        for label in (k, k + "/" + f):
            u = balance[label]
            if m:
                u["pairs"] += m
                u["unequal"] += sum(i != l for i, l in zip(x, y))
                u["difference"] += sum(y[:m]) - sum(x[:m])
            if len(x) != len(y):
                u["unique_I" if len(x) > len(y) else "unique_L"] += abs(len(x) - len(y))
                u["unmatched"] += sum(y[m:]) - sum(x[m:])
    spans = [max(times) - min(times) for times in bykey.values() if len(times) > 1]
    return dict(
        count=len(work),
        keys=len(bykey),
        repeat=len(spans),
        dispersion=spread(spans),
        shape={k: spread(times) for k, times in shape.items()},
        slow=max(work, key=lambda w: w[12]),
        slow_forward=max(work, key=lambda w: w[13]),
        mirror_gap=spread(gaps),
        no_twin=len(work) - len(changes),
        flips=len(flips),
        first=flips[:1],
        replacement=spread(changes),
    ), dict(balance)


def validate_rounds(path, measures, work):
    costs = defaultdict(list)
    for w in work:
        costs[w[2], w[3], w[5], w[6], w[7]].append(w[12])
    flows = measures["flows"]
    worst = max(sorted(flows), key=lambda f: F(flows[f]["loss"]))
    lines = [
        "flow arm round members prefix selected width band ticks commit D1_n D1_ns V_n V_ns V_key".split()
    ]
    for f in sorted({worst, "8561", "8761", "8526", "7488"}):
        for a, rule in [("I", "IT"), ("L", "L")]:
            keys, _, rounds = expected(f, rule)
            for j, v in enumerate(rounds, 1):
                vals = []
                for stage in ("D1", "V"):
                    k = next((k for step, s, k in keys if step == j and s == stage), None)
                    seq = costs[f, a, j, stage, k]
                    vals.extend([len(seq), avg(seq) if seq else ""])
                lines.append(
                    [
                        f,
                        a,
                        j,
                        v["members"],
                        v["length"],
                        v["chosen"],
                        v["width"],
                        v["band"],
                        v["ticks"],
                        v["commit"],
                        *vals,
                        v["key"],
                    ]
                )
    check(
        path.read_bytes() == "".join("\t".join(map(str, row)) + "\n" for row in lines).encode(),
        "rounds",
    )


def compare_rows(path, want, typ=list):
    offset = 1
    try:
        for offset, (actual, ref) in enumerate(zip(exact(path, typ=typ), want, strict=True), 1):
            same(actual, ref, path.name)
    except Fault:
        raise
    except Exception as e:
        raise Fault(path, offset, e) from e


def audit(folder, out, formal=False):
    from experiments.E014.reference import estimate as curve, band

    if formal:
        verify_objects()
    plans = independent()
    same(plans, list(exact(ROOT / "schedule.gz", 8)), "precommit order")
    grid = curve(0)
    parts = defaultdict(list)
    units = defaultdict(list)
    costs = defaultdict(list)
    clocks = defaultdict(list)
    for sess in plans:
        launch = one(folder / f"s{sess['session']}/launch.gz")
        clocks["empty"].extend(windows(w) for w in launch["profile"]["empty"])
    trials = sessions(folder, plans, sha(HERE / "plan.json"))
    blocks, work, errors, prices, requests, matched, order = [], [], [], [], [], [], []
    ignored = 0
    for p, (z, ref) in zip((b for s in plans for b in s["blocks"]), trials, strict=True):
        s, b = z["session"], p["seed"]
        blocks.append([s, b, z["attempt"], z["den"]])
        bank = {tuple(tag): (r, x) for tag, r, x in zip(p["order"], z["runs"], ref, strict=True)}
        for idx, (f, a, n) in enumerate(p["order"]):
            r, x = bank[f, a, n]
            act = p["tables"][a][f]
            elapsed = r["window"][-1] - r["window"][0]
            prices.append(
                dict(
                    version="E023",
                    session=s,
                    block=b,
                    flow=f,
                    role=a,
                    mirror=n,
                    index=idx,
                    panel=idx // 8,
                    rule=act,
                    mapping=digest(p["tables"][a]),
                    price=elapsed,
                )
            )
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
                    p["order"][idx - 1][1] if idx else None,
                    "within" if idx % 4 else "start" if idx % 8 == 0 else "seam",
                    x["cost"],
                    r["window"],
                ]
            )
            cursor = windows(r["window"])
            clocks["stream"].append(cursor)
            ignored += x["unvisited"]
            for failure in x["bad"]:
                errors.append([s, b, f, a, n, *failure])
            keys, acts, _ = expected(f, act)
            for tag, actual, want in [("key", x["keys"], keys), ("selection", x["actions"], acts)]:
                for j, (obs, exp) in enumerate(zip_longest(actual, want), 1):
                    if obs != exp:
                        errors.append(
                            [
                                s,
                                b,
                                f,
                                a,
                                n,
                                tag,
                                j if tag == "selection" else (obs or exp)[0],
                                None,
                                obs,
                                exp,
                            ]
                        )
            twin, peer = bank[f, a, 1 - n]
            price = dict(x["cost"], D1_calls=0, V_calls=0)
            for l, (j, k, key) in enumerate(x["keys"]):
                row = r["body"]["rounds"][j - 1]
                col = {"V": "v", "D1": "d"}[k]
                u = row[col]["ns"]
                price[k + "_calls"] += 1
                m = len(row["out"])
                width = u["head"] // m
                bracket = windows(r["forwards"][l])
                clocks[k].append(bracket)
                e = j if k == "V" else j - 1
                matched_prefix = (
                    x["keys"][: l + 1] == peer["keys"][: l + 1]
                    and x["actions"][:e] == peer["actions"][:e]
                )
                mirror = twin["body"]["rounds"][j - 1][col]["ns"]["total"] if matched_prefix else None
                slot = band(width)
                fee = 1994 if k == "D1" else grid[(m - 1) * 4 + slot][0]
                work.append(
                    [
                        s,
                        b,
                        f,
                        a,
                        n,
                        j,
                        k,
                        key,
                        m,
                        width,
                        slot,
                        fee,
                        u["total"],
                        bracket[0],
                        u["read"],
                        bracket,
                        mirror,
                    ]
                )
            for k in ["D1", "V"]:
                parts[f, a, k].append(price[k])
            for group in ("all", f):
                costs[group + "/" + a].append(price)
            if a != "H":
                continue
            units[f].append(F(z["den"], 5000))
            comparison = [s, b, f, n]
            for role in "HR":
                item, u = bank[f, role, n]
                alt = p["tables"][role][f][0]
                fix, v = bank[f, alt, n]
                dt = item["elapsed"] - fix["elapsed"]
                comparison.append(
                    [
                        role,
                        alt,
                        item["elapsed"],
                        fix["elapsed"],
                        dt,
                        u["keys"] == v["keys"],
                        u["actions"] == v["actions"],
                    ]
                )
            matched.append(comparison)
            for i, src in sources(f).items():
                requests.append(
                    [
                        [s, b, f, n, i, src],
                        {
                            role: [p["tables"][role][f], timing(bank[f, role, n][0]["body"], i)]
                            for role in ARMS
                        },
                    ]
                )
    print("independent CPU", len(prices), len(work), len(requests) * 4, flush=True)
    stats = people_summary(requests)
    compares = dict(
        work=work,
        matched=matched,
        order=order,
        requests=requests,
        errors=errors,
        prices=prices,
        individual=sorted(stats.items()),
    )
    for name, lines in compares.items():
        compare_rows(out / (name + ".gz"), lines, dict if name == "prices" else list)
    counts = Counter(dict.fromkeys(["key", "selection", "q", "id", "ppm", "visited", "output"], 0))
    counts.update(e[5] for e in errors)
    report = decode((out / "summary.json").read_bytes())
    values = estimates(prices, units, parts, counts)
    comparable = not (counts["visited"] or counts["output"])
    if comparable:
        verify_measures(report["performance"], values)
        validate_rounds(out / "rounds.tsv", values, work)
    network, shares = network_summary(work, list(map(F, values["main"]["C"])))
    summary = dict(
        performance=values if comparable else None,
        status="complete" if comparable else "incomparable",
        numeric=dict(counts),
        blocks=blocks,
        first=errors[:1],
        ignored=ignored,
        clocks={k: [spread(v) for v in zip(*seq)] for k, seq in clocks.items()},
        physical=network if comparable else None,
        shared=shares,
        harm={a: stats[a + "/all"] for a in "ILR"},
        parts={k: {f: avg(v[f] for v in seq) for f in seq[0]} for k, seq in costs.items()},
    )
    for key, v in summary.items():
        same(report.get(key), text(v), key)
    check(set(summary) == set(report), "summary fields")
    check(
        {p.name for p in out.iterdir()}
        == {n + ".gz" for n in compares} | {"summary.json"} | ({"rounds.tsv"} if comparable else set()),
        "inventory",
    )
    print(
        "audited",
        summary["status"],
        "G",
        values["main"]["G"] if comparable else None,
        "J",
        values["main"]["J"] if comparable else None,
        dict(counts),
    )


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]), "--formal" in sys.argv)
