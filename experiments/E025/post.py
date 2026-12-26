"""Production reader. Reconstruct every paid pair; publish only after separate input audit."""

from collections import defaultdict
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from statistics import mean
import subprocess, sys
from experiments.E023.integrity import exact, one, same, check, wire, decode, digest, sha
from experiments.E013.work import save
from .origin import RULES, FLOWS, ROOT, PLAN, bind, schedule
from .cache import layout, resolve
from .publication import transact
from experiments.E024.strict import files


def duration(w):
    check(
        type(w) == list
        and len(w) == 6
        and all(type(t) == int and t >= 0 for t in w)
        and all(w[i] <= w[-i - 1] for i in range(3))
        and w[-1] > w[0],
        "clock window",
    )
    return w[-1] - w[0]


def follows(w, prev):
    duration(w)
    check(all(w[i] >= prev[-1 - i] for i in range(3)), "overlap")


def contains(outer, w):
    duration(w)
    check(all(outer[i] <= w[i] and w[-i - 1] <= outer[-i - 1] for i in range(3)), "outside")


def parts(record):
    z = record["window"]
    total = duration(z)
    vals = [0] * 5
    last = None
    for r in record["rounds"]:
        w, n = r["window"], r["fwd"]
        contains(z, w)
        if last is not None:
            follows(w, last)
        contains(w, n)
        last = w
        a, b = r["read"], r["decision"]
        check(type(a) == type(b) == int and n[-1] <= a <= b <= w[-1], "component clocks")
        for i, x in enumerate([n[0] - w[0], duration(n), a - n[-1], b - a, w[-1] - b]):
            vals[i] += x
    check(last and sum(vals) <= total, "incomplete")
    return vals + [total - sum(vals)]


def score(data, source, conditional):
    check(set(data) == set(product(range(1, 7), RULES, FLOWS, "UK", (0, 1))), "entire panel")
    check(
        all(len(x) == 6 and all(type(v) == int and v >= 0 for v in x) for x in data.values()),
        "accounting",
    )
    arms = {}
    for r in RULES:
        cells = {}
        components = {}
        for b in "UK":
            components[b] = [
                sum(x)
                for x in zip(*(v for k, v in data.items() if k[1] == r and k[3] == b), strict=True)
            ]
            for s, m in product(range(1, 7), (0, 1)):
                cells[b, s, m] = sum(sum(data[s, r, f, b, m]) for f in FLOWS)
        W = {b: [F(cells[b, s, 0] + cells[b, s, 1], 2) for s in range(1, 7)] for b in "UK"}
        g = [u - k for u, k in zip(W["U"], W["K"], strict=True)]
        mirror = [F(sum(cells["U", s, m] - cells["K", s, m] for s in range(1, 7)), 6) for m in range(2)]
        loo = [(sum(g) - v) / 5 for v in g]
        arms[r] = dict(
            U=list(map(str, W["U"])),
            K=list(map(str, W["K"])),
            gain=str(mean(g)),
            ratio=str(mean(g) / mean(W["U"])),
            mirror=list(map(str, mirror)),
            loo=list(map(str, loo)),
            sensitive=min(g + mirror + loo) > 0,
            parts=components,
        )
    return dict(
        source=source,
        primary=arms["L"]["gain"],
        conditional=conditional,
        arms=arms,
        extra=[str(F(arms[x]["gain"]) - F(arms["A"]["gain"])) for x in ("L", "IT")],
    )


def proof(row, contexts, storage, arm, where):
    x = row["proof"]
    p, q = row["p"], row["q"]
    n = len(contexts)
    same(x["projection"], [n, q, 50304], where + " logits")
    pos = []
    masks = []
    same(len(x["kv"]), n if arm == "K" else 0, where + " KV")
    for j, (who, ctx, c, nodes) in enumerate(
        zip(row["members"], contexts, row["c"], row["paths"], strict=True)
    ):
        tag = where + " " + who
        a = layout(ctx, c, nodes, p, q)
        ids = x["ids"][j]
        same(
            ids[: len(ctx) - c + len(nodes)],
            a["keys"][p : p + len(ctx) - c + len(nodes)],
            tag + " query",
        )
        check(len(ids) == q and all(type(k) == int and 0 <= k < 50277 for k in ids), tag + " pad")
        pos.append(a["position"])
        masks.append(a["mask"])
        if arm == "U":
            continue
        z = x["kv"][j]
        tags = z["rows"]
        check(len(tags) == len(ctx) + len(nodes), tag + " rows")
        for t, cols in enumerate(tags):
            check(
                len(cols) == 6
                and all(
                    type(h) == str and len(h) == 64 and all(d in "0123456789abcdef" for d in h)
                    for h in cols
                ),
                tag + f" KV {t}",
            )
        old = storage.get(who, [])
        same(tags[:c], old, tag + " previous")
        visits = row["visit"][j][1:]
        indices = [*range(len(ctx)), *(len(ctx) - 1 + k for k in visits)]
        same(z["keep"], [i if i < c else p + i - c for i in indices], tag + " keep")
        written = [tags[i] for i in indices]
        for i, (a1, a2) in enumerate(zip(z["written"], written, strict=True)):
            for layer, (u, v) in enumerate(zip(a1, a2, strict=True)):
                same(u, v, tag + f" written row {i} layer {layer}")
        storage[who] = written
    same(x["pos"], pos, where + " positions")
    same(x["see"], masks, where + " attention")
    same(
        x["layers"], [[i, p, q, p + q, digest(pos), digest(masks)] for i in range(6)], where + " layers"
    )


def inspect(record, label, path, bank, baseline):
    same({k: v for k, v in record.items() if k not in ("window", "rounds")}, label, "run identity")
    f, r, b = (label[k] for k in ("flow", "rule", "arm"))
    diag = label["uid"][1] == "diag"
    ctx = {f + i: list(bank["N0" + f[0] + i]) for i in "ABCD"}
    v = defaultdict(int)
    made = defaultdict(int)
    storage = {}
    changed = False
    for row, expected in zip(record["rounds"], path, strict=True):
        where = f"{label['uid']}/{r}/{f}/{b}/{expected['step']}"
        same({k: row[k] for k in expected}, expected, where + " plan")
        names = row["members"]
        nodes = row["paths"]
        xs = [ctx[i] for i in names]
        h = list(map(len, xs))
        ver = [v[i] if b == "K" else 0 for i in names]
        c = [a - 1 if n else 0 for a, n in zip(h, ver)]
        p = max(c)
        q = max(a - d + len(t) for a, d, t in zip(h, c, nodes))
        key = digest(
            [label["uid"], r, f, b, label["mirror"], row["step"], names, nodes, xs, c, ver, p, q]
        )
        same(
            [row[k] for k in ("h", "c", "versions", "p", "q", "signature")],
            [h, c, ver, p, q, key],
            where + " identity",
        )
        if diag:
            proof(row, xs, storage, b, where)
        for i, t, pred, visit, out in zip(
            names, nodes, row["pred"], row["visit"], row["out"], strict=True
        ):
            tag = where + "/" + i
            check(made[i] < 12 and all(type(z) == int and 0 <= z < 50277 for z in pred), tag)
            same(resolve(t, pred, 12 - made[i]), out, tag + " prediction")
            same(visit, [0] + [t.index(out[:u]) + 1 for u in range(1, len(out))], tag + " visited")
            for j, k in enumerate(pred):
                row_key = (r, f, row["step"], i, j)
                first = baseline.setdefault(
                    row_key, ({}, j in visit, digest(ctx[i] + (t[j - 1] if j else [])))
                )
                if diag:
                    first[0][b] = k
                if first[0][b] != k:
                    check(j not in visit, tag + " visited change")
                    changed = True
            ctx[i].extend(out)
            made[i] += len(out)
            v[i] += 1
            if made[i] == 12:
                storage.pop(i, None)
    check(len(made) == 4 and set(made.values()) == {12} and not storage, "incomplete path")
    return changed


def serial(folder, baseline, paths):
    streams = []
    count = 0
    changed = False
    for i, (a, ((r, f, j, o, node), (pred, seen, key))) in enumerate(
        zip(exact(folder / "s0/details.gz", 1394), baseline.items(), strict=True)
    ):
        tag = f"s0/{r}/{f}/{j}/{o}/{node}"
        same(
            [a[k] for k in ("rule", "flow", "step", "owner", "node", "seen", "key")],
            [r, f, j, o, node, seen, key],
            tag,
        )
        top = a["top"]
        t = pred["U"]
        same([v[0] for v in top[:2]], [t, pred["K"]], tag + " top")
        flag = (
            not i
            or any(x[0] != t or x[1] - x[-1] <= 0.001 for x in top)
            or any(abs(u - v) >= 0.001 for _, u, v in a["delta"])
        )
        same(a["high"] is not None, flag, tag + " precision")
        if flag:
            count += 1
            if [r, f] not in streams:
                streams.append([r, f])
        if any(x[0] != t for x in top + (a["high"]["top"] if flag else [])):
            check(not seen, tag + " visited mismatch")
            changed = True
    calls = 2 * sum(len(paths[r, f]) for r, f in streams)
    same(
        one(folder / "s0/precision.gz"),
        dict(flows=streams, tree_calls=calls, serial_calls=count, promoted=6 * (calls + count)),
        "FP64 coverage",
    )
    return changed


def read(folder):
    bank = {x["id"]: x["ids"] for x in exact(Path("results/E019/trace.gz"), 32)}
    paths = {(x["rule"], x["flow"]): x["rounds"] for x in exact(ROOT / "paths.gz", 24)}
    seq = schedule()
    same(list(exact(ROOT / "schedule.gz", len(seq))), seq, "schedule")
    batch = one(folder / "batch.gz")
    same(batch["order"], list(range(7)), "process order")
    check(
        batch["machine"] == "Apple M4" and batch["clock"] == "mach_absolute_time()" and batch["batch"],
        "domain",
    )
    prev = batch["start"]
    check(type(prev) == int and prev >= 0, "batch start")
    pids = set()
    data = {}
    pairs = defaultdict(dict)
    baseline = {}
    conditional = False
    for s in range(7):
        d = folder / f"s{s}"
        launch = one(d / "launch.gz")
        end = one(d / "end.gz")
        same(one(d / "env.gz"), decode(PLAN.read_bytes())["cpu"], "environment")
        same(
            [launch[k] for k in ("session", "batch", "clock")],
            [s, batch["batch"], batch["clock"]],
            f"s{s} provenance",
        )
        same(end, dict(session=s, batch=batch["batch"], end=end["end"], error=None), f"s{s} receipt")
        begin = launch["start"]
        check(type(begin) == int and begin >= prev, f"s{s - 1} end {prev} overlaps s{s} {begin}")
        check(type(launch["pid"]) == int and launch["pid"] not in pids, f"s{s} pid")
        pids.add(launch["pid"])
        last = None
        for kind, count in [("warm", 6), ("run", 96)] if s else [("diag", 48)]:
            ids = [x for x in seq if x["uid"][:2] == [s, kind]]
            file = d / ("warm.gz" if kind == "warm" else "runs.gz")
            for desc, x in zip(ids, exact(file, count), strict=True):
                r, f, b, m = (desc[k] for k in ("rule", "flow", "arm", "mirror"))
                tag = f"{desc['uid']}/{r}/{f}/{b}"
                try:
                    if last is not None:
                        follows(x["window"], last)
                    last = x["window"]
                    check(last[0] >= begin, "early")
                    amounts = parts(x)
                    conditional |= inspect(x, desc, paths[r, f], bank, baseline)
                except Exception as e:
                    raise ValueError(f"{tag} {e}") from e
                if kind == "run":
                    data[s, r, f, b, m] = amounts
                    for z in x["rounds"]:
                        pairs[r, f, s, m, z["step"]][b] = [duration(z[k]) for k in ("window", "fwd")]
        prev = end["end"]
        check(type(prev) == int and prev >= last[-1], f"s{s} end")
        if not s:
            conditional |= serial(folder, baseline, paths)
    for key in pairs:
        same(sorted(pairs[key]), ["K", "U"], "pair")
    result = []
    for r, f, s, m in product(RULES, FLOWS, range(1, 7), (0, 1)):
        for z in paths[r, f]:
            j = z["step"]
            p = pairs[r, f, s, m, j]
            result.append([r, f, s, m, j, p["U"][0], p["K"][0], p["U"][1], p["K"][1]])
    return data, result, conditional


def post(folder, out, formal=False):
    def build(tmp):
        source = bind(folder, formal)
        data, rows, conditional = read(folder)
        stats = score(data, source, conditional)
        save(tmp / "pairs.gz", rows)
        (tmp / "metrics.json").write_bytes(wire(stats) + b"\n")
        return dict(
            status="complete",
            source=source,
            primary=stats["primary"],
            conditional=conditional,
            metrics=sha(tmp / "metrics.json"),
            pairs=sha(tmp / "pairs.gz"),
            raw=digest(files(folder)),
        )

    def audit(tmp):
        cmd = [sys.executable, "-S", "-m", "experiments.E025.audit", str(folder), str(tmp)]
        subprocess.run(cmd + (["--formal"] if formal else []), check=True)

    return transact(out, build, audit)


if __name__ == "__main__":
    r = post(Path(sys.argv[1]), Path(sys.argv[2]), "--formal" in sys.argv)
    print("post", r)
    check(r["status"] == "complete", "post failed")
