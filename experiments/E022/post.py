"""No-weights, fail-closed paired analysis for both fresh and archived sessions."""

import sys
from collections import Counter, defaultdict
from functools import cache
from itertools import zip_longest
from pathlib import Path
from fractions import Fraction as Q
from experiments.E013.work import dump, save
from experiments.E021.metrics import windows
from experiments.E021.past import wire
from .analysis import person, harms, contrasts, verdict, effect, mean
from .entry import Table, simulate
from .format import N, ARMS, require, same, one, sha, ROOT, decode
from .protocol import checked, FILE
from . import reader, oracle


@cache
def forecast(f, a):
    _, r, _ = simulate(f, f, "check-" + f + a, Table(dict.fromkeys(N, a)))
    ev = r["events"]
    keys = [[u["step"], u["stage"], u["physical_key"]] for u in ev if u["event"] == "start"]
    choice = {u["step"]: u["winner"]["ids"] for u in ev if u["event"] == "select"}
    return keys, [choice.get(j) for j in range(1, keys[-1][0] + 1)]


def changes(r):
    x = r["body"]
    ref = reader.inputs()[1]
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


def trusted(folder):
    same(index(folder), decode((ROOT / "acquisition.json").read_bytes()), "trusted acquisition")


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


def perturbations(bank, b, j):
    for (f, a, n), (r, v) in bank.items():
        other, y = bank[f, a, 1 - n]
        for m, (i, k, key) in enumerate(v["keys"]):
            twin = None
            if (
                v["keys"][: m + 1] == y["keys"][: m + 1]
                and v["actions"][: i - 1] == y["actions"][: i - 1]
            ):
                twin = other["body"]["rounds"][i - 1]["d" if k == "D1" else "v"]["ns"]["total"]
            total = r["body"]["rounds"][i - 1]["d" if k == "D1" else "v"]["ns"]["total"]
            d = effect(a, total, twin) if twin is not None else None
            yield [
                b,
                f,
                a,
                n,
                i,
                k,
                key,
                total,
                twin,
                windows(r["forwards"][m]),
                d,
                j + d if d is not None else None,
            ]


def turns(trials, j, blocks):
    ok = [t for t in trials if t[-2] is not None]
    delta = [x[-2] / 56 for x in ok]

    def sgn(v):
        return (v > 0) - (v < 0)

    flip = [t for t in ok if sgn(j + t[-2] / 56) != sgn(j)]
    local = [t for t in ok if sgn(t[-1]) != sgn(blocks[t[0] - 22001]["J"])]
    return dict(
        missing=len(trials) - len(ok),
        replacement=[j + min(delta), j + max(delta)] if delta else None,
        flips=len(flip),
        first=next(iter(flip), None),
        block_flips=len(local),
        block_first=next(iter(local), None),
        slowest=max(trials, key=lambda t: t[7]),
    )


def rollup(groups):
    out = {}
    for k, rows in groups.items():
        out[k] = dict(n=len(rows), **{u: mean(v[u] for v in rows) for u in rows[0]})
    return out


def process(folder, plans, out):
    paired = []
    errors = []
    counts = Counter(dict.fromkeys("ppm q id selection key visited output".split(), 0))
    missed = 0
    people = []
    blocks = []
    clocks = defaultdict(list)
    trials = []
    order = defaultdict(list)
    breakdown = defaultdict(list)
    aligned = Counter()
    ledger = []
    units = []
    path_cost = defaultdict(list)
    specs = [b for p in plans for b in p["blocks"]]
    for s in range(1, 8):
        for w in one(folder / f"s{s}/launch.gz")["profile"]["empty"]:
            clocks["empty"].append(windows(w))
    streams = [m.sessions(folder, plans, sha(FILE)) for m in (reader, oracle)]
    for p, (z, recs), (clone, refs) in zip(specs, *streams, strict=True):
        b = z["seed"]
        s = z["session"]
        same(z, clone, "paired block")
        t = p["tables"]
        k = sum(t["Q"][f] != t["H"][f] for f in N) // 2
        bank = {}
        last = None
        for idx, (r, u, v) in enumerate(zip(z["runs"], recs, refs, strict=True)):
            f, a, n = p["order"][idx]
            bank[f, a, n] = r, v
            same(v["keys"], u["keys"], "jobs")
            same(v["cost"], {key: u["cost"][key] for key in v["cost"]}, "price")
            skip, bad = numeric(r, v)
            missed += skip
            for e in bad:
                counts[e[0]] += 1
                errors.append([b, f, a, n, *e])
            clocks["stream"].append(windows(r["window"]))
            comp = dict(v["cost"])
            for name in ("D1", "V"):
                comp["calls_" + name] = comp["heads_" + name] = 0
            for (j, name, key), win in zip(r["keys"], r["forwards"], strict=True):
                clocks[name].append(windows(win))
                comp["calls_" + name] += 1
                job = r["body"]["rounds"][j - 1]["d" if name == "D1" else "v"]["ns"]
                comp["heads_" + name] += job["head"]
                ledger.append([b, f, k, a, n, j, name, key, job["head"], job["total"]])
            for group in (f, "k" + str(k), f"s{s}" + f, "global"):
                breakdown[group + "/" + a].append(comp)
            for order_key in (
                f"half/{n}",
                f"position/{idx % 4}",
                f"stream/{idx // 8}",
                f"previous/{last or 'start'}",
                ("mirror" if idx % 8 == 4 else "within" if idx % 4 else "boundary"),
            ):
                order[a + "/" + order_key].append(comp["T"])
            last = a
        values = {f: {a: mean(bank[f, a, n][0]["elapsed"] for n in (0, 1)) for a in ARMS} for f in N}
        result = contrasts(values, t)
        blocks.append(dict(result, b=b, k=k, session=s, den=z["den"], attempt=z["attempt"]))
        trials.extend(perturbations(bank, b, result["J"]))
        for f in N:
            hh, qq = t["H"][f], t["Q"][f]
            row = values[f]
            paired.append(
                [s, b, k, f, hh, qq, *[row[a] for a in ARMS], row["Q"] - row["H"], row["L"] - row["I"]]
            )
            for n in [0, 1]:
                for c in "ABCD":
                    people.append(
                        [
                            [b, f + c, n],
                            {a: [t[a][f], person(bank[f, a, n][0]["body"], f + c)] for a in ARMS},
                        ]
                    )
                h, v = bank[f, "H", n]
                q, y = bank[f, "Q", n]
                tag = "same" if hh == qq else "diff"
                aligned[tag] += 1
                mismatch = []
                for name, u, w in [
                    ("selection", v["actions"], y["actions"]),
                    ("keys", v["keys"], y["keys"]),
                    ("tokens", h["body"]["tokens"], q["body"]["tokens"]),
                ]:
                    aligned[tag + "_" + name] += int(u != w)
                    if u != w:
                        mismatch.append(name)
                role = tag + ("/changed" if mismatch else "/identical")
                gap = {k: y["cost"][k] - v["cost"][k] for k in v["cost"]}
                path_cost[role].append(gap)
                units.append([b, f, n, hh, qq, mismatch, gap])
                for d in (
                    tag,
                    f"half/{n}",
                    f"order/{p['order'].index([f, 'Q', n]) % 4}",
                    f"stream/{p['order'].index([f, 'Q', n]) // 8}",
                ):
                    order["Q-H/" + d].append(gap["T"])
    result = verdict(blocks, not counts["output"] and not counts["visited"])
    result.update(
        counts=dict(counts),
        unvisited=missed,
        first=errors[:1],
        forwards=len(trials),
        pairs=dict(aligned),
        changed=bool(counts["key"] or counts["selection"]),
    )
    if out:
        save(out / "deviations.gz", errors)
        save(out / "requests.gz", map(wire, people))
        save(out / "work.gz", ledger)
        save(out / "mirror.gz", map(wire, trials))
        save(out / "matched.gz", units)
        dump(out / "clocks.json", wire({d: ranges(vals) for d, vals in clocks.items()}))
        if result["status"] == "complete":
            result["sensitivity"] = turns(trials, result["J"], blocks)
            dump(out / "order.json", wire({d: distribution(vals) for d, vals in order.items()}))
            dump(out / "cost.json", wire(dict(groups=rollup(breakdown), aligned=rollup(path_cost))))
            dump(out / "harm.json", wire(harms(people)))
            dump(out / "blocks.json", wire(blocks))
            with (out / "paired.tsv").open("x") as fp:
                print("session block k flow h q I L H Q Q-H L-I".replace(" ", "\t"), file=fp)
                for row in paired:
                    print(*row, sep="\t", file=fp)
    return result


def status(folder, out=None, formal=False):
    if out:
        out.mkdir()
    try:
        if formal:
            trusted(folder)
        result = process(folder, checked(), out)
    except (
        OSError,
        ValueError,
        TypeError,
        AssertionError,
        KeyError,
        IndexError,
        EOFError,
        AttributeError,
        OverflowError,
        StopIteration,
    ) as err:
        result = dict(status="invalid or incomplete", error=str(err)[:300])
    if out:
        dump(out / "summary.json", wire(result))
    return result


if __name__ == "__main__":
    result = status(Path(sys.argv[1]), Path(sys.argv[2]), "--formal" in sys.argv[3:])
    print(wire(result))
    sys.exit(0 if result["status"] == "complete" else 2)
