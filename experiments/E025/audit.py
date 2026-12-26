"""Independent CPU evidence audit (standard library only).

Reconstruct each window from E019 integer inputs and actual predictions. The
only common gates with post are file/version identity and JSON encoding.
"""

from fractions import Fraction
from itertools import product, combinations
from math import isfinite
from pathlib import Path
from random import Random
import re
import sys

from experiments.evidence import decode
from experiments.E019.reference import inputs
from experiments.E023.integrity import exact, one, sha, check, digest, same
from experiments.E023.reference import sources
from .reference import RULES, FLOWS, path


BASE = Path("results/E025")
SESSIONS = range(1, 7)


def order(s):
    items = list(product(RULES, FLOWS))
    records = []
    kind = "warm" if s else "diag"
    for r, f in items:
        if s and f != FLOWS[0]:
            continue
        for arm in "UK":
            records.append(dict(uid=[s, kind, len(records)], rule=r, flow=f, arm=arm, mirror=-1))
    if s:
        perm = list(range(len(items)))
        Random(25000 + s).shuffle(perm)
        for k, j in enumerate(perm):
            r, f = items[j]
            for i in range(4):
                arm = "UKKU"[(i + 2 * ((s - 1 + j) % 2)) % 4]
                records.append(dict(uid=[s, "run", 4 * k + i], rule=r, flow=f, arm=arm, mirror=i // 2))
    return records


def natural(x):
    return type(x) is int and x >= 0


def array(v, n, note):
    check(type(v) is list and len(v) == n, note + " shape")
    return v


def span(x, prev, note, empty=False):
    array(x, 6, note)
    check(all(map(natural, x)), note + " ns")
    for j, clock in enumerate(("wall", "thread", "process")):
        check(prev[j] <= x[j] <= x[5 - j], f"{note} {clock} {prev[j]} vs {x}")
    check(empty or x[0] < x[-1], note + " empty window")
    return x[5:2:-1]


def token(t):
    return natural(t) and t < 50277


def shape(context, paths, c):
    return max(c), max(len(x) + len(t) - z for x, t, z in zip(context, paths, c, strict=True))


def proof(actual, context, paths, c, visits, owners, prior, where, arm):
    """Physical columns vs logical prefixes; compare per-layer digests along owner edges."""
    m = len(owners)
    p, q = shape(context, paths, c)
    check(set(actual) == {"ids", "see", "pos", "projection", "layers", "kv"}, where + " proof")
    for key in ("ids", "see", "pos"):
        array(actual[key], m, where + " " + key)
    array(actual["kv"], 0 if arm == "U" else m, where + " kv")
    same(actual["projection"], [m, q, 50304], where + " projection")
    moved = {}
    for i, owner in enumerate(owners):
        note = f"{where}/{owner}"
        hist = c[i]
        x = context[i]
        branch = paths[i]
        h = len(x)
        new = h - hist
        valid = new + len(branch)
        ids = array(actual["ids"][i], q, note)
        check(all(map(token, ids)), note + " invalid embedding")
        same(ids[:valid], x[hist:] + [b[-1] for b in branch], note + " network input")
        positions = list(range(hist, h)) + [h + len(b) - 1 for b in branch] + [0] * (q - valid)
        same(actual["pos"][i], positions, note + " position")
        # A legal query attends to its own history and its chain, not the
        # numeric interval up to the current physical column.
        view = [list(range(hist)) + list(range(p, p + a + 1)) for a in range(new)]
        cols = {tuple(b): p + new + j for j, b in enumerate(branch)}
        for b in branch:
            view.append(view[new - 1] + [cols[tuple(b[:d])] for d in range(1, len(b) + 1)])
        view.extend([[p + j] for j in range(valid, q)])
        for j, keys in enumerate(array(actual["see"][i], q, note)):
            same(keys, view[j], f"{note}/row{j} mask")
        if arm == "U":
            continue
        kv = actual["kv"][i]
        check(set(kv) == {"rows", "keep", "written"}, note + " kv fields")
        src = array(kv["rows"], h + len(branch), note)
        same(len(prior.get(owner, [])), hist, note + " history")
        for j, codes in enumerate(src):
            row = f"{note}/row{j}"
            for layer, code in enumerate(array(codes, 6, row)):
                site = f"{row}/layer{layer}"
                check(type(code) is str and re.fullmatch("[0-9a-f]{64}", code), site)
                if j < hist:
                    same(code, prior[owner][j][layer], site + " inherited")
        compact = list(range(h)) + [h + j - 1 for j in visits[i][1:]]
        physical = [j if j < hist else p + j - hist for j in compact]
        same(kv["keep"], physical, note + " index_select")
        written = array(kv["written"], len(compact), note + " written")
        for j, pos in enumerate(compact):
            for layer, val in enumerate(array(written[j], 6, note)):
                same(val, src[pos][layer], f"{note}/row{j}/layer{layer} writeback")
        moved[owner] = written
    for i, row in enumerate(array(actual["layers"], 6, where)):
        same(row, [i, p, q, p + q, digest(actual["pos"]), digest(actual["see"])], f"{where}/layer{i}")
    return moved


def warning(top, delta, where):
    """Check all jointly observable constraints before applying precision triggers."""
    seen = [{}, {}, {}]

    def remember(i, key, score):
        check(token(key) and type(score) is float and isfinite(score), where + " logit")
        same(seen[i].setdefault(key, score), score, where + " inconsistent logit")

    margins = []
    for i, row in enumerate(array(top, 3, where)):
        a, v, b, w = array(row, 4, where)
        remember(i, a, v)
        remember(i, b, w)
        check(a != b and (v > w or v == w and a < b), where + " rank")
        margins.append(v - w)
    limits = []
    pairs = list(combinations(range(3), 2))
    for (i, j), row in zip(pairs, array(delta, 3, where), strict=True):
        key, x, y = array(row, 3, where)
        remember(i, key, x)
        remember(j, key, y)
        limits.append(abs(x - y))
    for i, obs in enumerate(seen):
        a, _, b, w = top[i]
        for k, t in obs.items():
            check(k in (a, b) or t < w or t == w and k > b, where + " outside top two")
    for (i, j), bound, row in zip(pairs, limits, delta, strict=True):
        for k in seen[i].keys() & seen[j].keys():
            e = abs(seen[i][k] - seen[j][k])
            check(e < bound or e == bound and k >= row[0], where + " max error")
    return len({x[0] for x in top}) > 1 or min(margins) <= 0.001 or max(limits) >= 0.001


def estimate(rows, source, conditional):
    """Each observation carries six disjoint durations. Sum them for the total."""
    keys = set(product(SESSIONS, RULES, FLOWS, "UK", (0, 1)))
    ns = {}
    for s, r, f, b, m, v in rows:
        k = (s, r, f, b, m)
        check(type(s) is type(m) is int and k in keys and k not in ns, "repeat/alien price")
        check(all(map(natural, array(v, 6, "price"))) and sum(v) > 0, "duration")
        ns[k] = v
    check(ns.keys() == keys, "missing price")
    arms, gains = {}, {}
    for r in RULES:

        def total(s, b, m):
            return sum(sum(ns[s, r, f, b, m]) for f in FLOWS)

        both = {b: [Fraction(total(s, b, 0) + total(s, b, 1), 2) for s in SESSIONS] for b in "UK"}
        by_s = [x - y for x, y in zip(both["U"], both["K"], strict=True)]
        gain = gains[r] = sum(by_s) / len(SESSIONS)
        two = [
            Fraction(sum(total(s, "U", m) - total(s, "K", m) for s in SESSIONS), len(SESSIONS))
            for m in (0, 1)
        ]
        leave = [(sum(by_s) - x) / (len(SESSIONS) - 1) for x in by_s]
        parts = {}
        for b in "UK":
            vectors = [v for (_, k, _, a, _), v in ns.items() if (k, a) == (r, b)]
            parts[b] = list(map(sum, zip(*vectors, strict=True)))
        arms[r] = dict(
            U=list(map(str, both["U"])),
            K=list(map(str, both["K"])),
            gain=str(gain),
            ratio=str(gain * len(SESSIONS) / sum(both["U"])),
            mirror=list(map(str, two)),
            loo=list(map(str, leave)),
            sensitive=min(by_s + two + leave) > 0,
            parts=parts,
        )
    return dict(
        source=source,
        conditional=conditional,
        primary=str(gains["L"]),
        arms=arms,
        extra=[str(gains[r] - gains["A"]) for r in ("L", "IT")],
    )


def observe(record, spec, steps, prev, diag, pairs):
    s, kind, index = spec["uid"]
    rule, flow, arm, mirror = (spec[k] for k in ("rule", "flow", "arm", "mirror"))
    origin = f"s{s}/{kind}[{index}]/{flow}/{rule}/{arm}/{mirror}"
    check(set(record) == set(spec) | {"rounds", "window"}, origin + " fields")
    same({k: record[k] for k in spec}, spec, origin + " order")
    outer = record["window"]
    stop = span(outer, prev, origin)
    cursor = outer[:3]
    ctx = {n: list(inputs()[0][source]["ids"]) for n, source in sources(flow).items()}
    produced = {n: 0 for n in ctx}
    age = {n: 0 for n in ctx}
    cache = {}
    parts = [0] * 5
    conditional = False
    diag_rows = []
    for row, plan in zip(array(record["rounds"], len(steps), origin), steps, strict=True):
        step, who, paths = (plan[k] for k in ("step", "members", "paths"))
        note = f"{origin}/step{step}"
        seq = [ctx[i] for i in who]
        h = [len(t) for t in seq]
        versions = [age[i] if arm == "K" else 0 for i in who]
        c = [l - 1 if v else 0 for l, v in zip(h, versions, strict=True)]
        p, q = shape(seq, paths, c)
        signature = digest(
            [spec["uid"], rule, flow, arm, mirror, step, who, paths, seq, c, versions, p, q]
        )
        public = dict(plan, c=c, versions=versions, h=h, p=p, q=q, signature=signature)
        private = {"window", "fwd", "read", "decision", "pred", "visit"}
        if not s:
            private.add("proof")
        check(set(row) == set(public) | private, note + " fields")
        same({k: row[k] for k in public}, public, note + " binding and commit")

        win, net, read, decision = (row[k] for k in ("window", "fwd", "read", "decision"))
        cursor = span(win, cursor, note)
        last = span(net, win[:3], note + " network")
        check(all(a <= b for a, b in zip(last, cursor, strict=True)), note + " late network")
        check(
            natural(read) and natural(decision) and net[-1] <= read <= decision <= win[-1],
            note + " read or decision",
        )
        times = [win[0], net[0], net[-1], read, decision, win[-1]]
        for j in range(5):
            parts[j] += times[j + 1] - times[j]

        outputs, visited = [], []
        preds = array(row["pred"], len(who), note)
        for owner, tree, pr in zip(who, paths, preds, strict=True):
            here = f"{note}/{owner}"
            check(all(map(token, array(pr, 1 + len(tree), here))), here + " prediction")
            child = {tuple(t): a for a, t in enumerate(tree, 1)}
            out = []
            visit = []
            while len(out) + produced[owner] < 12:
                at = child[tuple(out)] if out else 0
                visit.append(at)
                out.append(pr[at])
                if out[-1] == 0 or tuple(out) not in child:
                    break
            outputs.append(out)
            visited.append(visit)
            for j, (t, b) in enumerate(zip(pr, [[]] + tree, strict=True)):
                key = rule, flow, step, owner, j
                if not s:
                    diag[key, arm] = t
                    if arm == "K":
                        diag_rows.append((key, j in visit, digest(ctx[owner] + b)))
                elif t != diag[key, arm]:
                    check(j not in visit, f"{here}/node{j} measured visited prediction")
                    conditional = True
        same(visited, row["visit"], note + " visited")
        same(outputs, plan["out"], note + " greedy predictions")
        if not s:
            cache = proof(row["proof"], seq, paths, c, visited, who, cache, note, arm)
        if kind == "run":
            key = rule, flow, s, mirror, step
            pair = pairs.setdefault(key, {})
            check(arm not in pair, note + " duplicate arm")
            pair[arm] = (win[-1] - win[0], net[-1] - net[0])
        for owner, new in zip(who, outputs, strict=True):
            ctx[owner].extend(new)
            produced[owner] += len(new)
            age[owner] += 1
            if new[-1] == 0 or produced[owner] == 12:
                cache.pop(owner, None)
                del ctx[owner]
    check(not ctx and not cache, origin + " unfinished")
    check(all(a <= b for a, b in zip(cursor, stop, strict=True)), origin + " late round")
    parts.append(outer[-1] - outer[0] - sum(parts))
    check(parts[-1] >= 0, origin + " overlapping parts")
    return stop, parts, conditional, diag_rows


def diagnostics(root, diag, vertices, plans):
    conditional = False
    streams = []
    count = 0
    rows = exact(root / "details.gz", len(vertices))
    for n, (record, (key, seen, identity)) in enumerate(zip(rows, vertices, strict=True)):
        r, f, j, i, k = key
        note = f"s0/{r}/{f}/step{j}/{i}/node{k}"
        fields = dict(rule=r, flow=f, step=j, owner=i, node=k, seen=seen, key=identity)
        check(set(record) == set(fields) | {"top", "delta", "high"}, note + " fields")
        same({h: record[h] for h in fields}, fields, note + " identity")
        t, d, h = (record[v] for v in ("top", "delta", "high"))
        needed = warning(t, d, note) or n == 0
        predictions = [x[0] for x in t]
        same(predictions[:2], [diag[key, a] for a in "UK"], note + " top1")
        check(needed == (h is not None), note + " precision trigger")
        if needed:
            check(set(h) == {"top", "delta"}, note + " FP64")
            warning(h["top"], h["delta"], note + " FP64")
            predictions.extend(x[0] for x in h["top"])
            count += 1
            if [r, f] not in streams:
                streams.append([r, f])
        if len(set(predictions)) > 1:
            check(not seen, note + " visited disagreement")
            conditional = True
    both = 2 * sum(len(plans[r, f]) for r, f in streams)
    same(
        one(root / "precision.gz"),
        dict(flows=streams, tree_calls=both, serial_calls=count, promoted=6 * (both + count)),
        "FP64 calls",
    )
    return conditional


def rebuild(folder, source):
    frozen = [path(f, r) for r, f in product(RULES, FLOWS)]
    same(list(exact(BASE / "paths.gz", len(frozen))), frozen, "independent paths")
    plans = {(p["rule"], p["flow"]): p["rounds"] for p in frozen}
    units = [spec for s in range(7) for spec in order(s)]
    same(list(exact(BASE / "schedule.gz", len(units))), units, "independent randomized order")
    batch = one(folder / "batch.gz")
    common = {k: batch[k] for k in ("revision", "tree", "batch")}
    common.update(plan=sha(BASE / "plan.json"), clock="mach_absolute_time()")
    check(re.fullmatch("[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}", common["batch"]), "batch UUID")
    wall = batch["start"]
    check(natural(wall), "batch clock")
    same(batch, dict(common, start=wall, machine="Apple M4", order=list(range(7))), "batch")
    observations = []
    vertices = []
    diag, pairs = {}, {}
    pids = set()
    conditional = False
    original = Path("results/E024/cpu/s1")
    env = one(original / "env.gz")
    clocks = one(original / "launch.gz")["profile"]["clocks"]
    for s in range(7):
        root = folder / f"s{s}"
        launch = one(root / "launch.gz")
        start, pid, profile = (launch[k] for k in ("start", "pid", "profile"))
        check(natural(start) and wall <= start, f"s{s - 1}/s{s} overlap {wall} vs {start}")
        check(natural(pid) and pid and pid not in pids, f"s{s} pid")
        pids.add(pid)
        same(launch, dict(common, session=s, pid=pid, start=start, profile=profile), f"s{s} launch")
        same(one(root / "env.gz"), env, f"s{s} model environment")
        empty = array(profile["empty"], 128, f"s{s} profile")
        same(profile, dict(clocks=clocks, empty=empty), f"s{s} clocks")
        prev = [start, 0, 0]
        for j, t in enumerate(empty):
            prev = span(t, prev, f"s{s} empty[{j}]", empty=True)
        for kind in ("warm", "run") if s else ("diag",):
            expected = [t for t in order(s) if t["uid"][1] == kind]
            actual = exact(root / ("warm.gz" if kind == "warm" else "runs.gz"), len(expected))
            for record, spec in zip(actual, expected, strict=True):
                r, f = spec["rule"], spec["flow"]
                prev, parts, diff, extra = observe(record, spec, plans[r, f], prev, diag, pairs)
                vertices.extend(extra)
                conditional |= diff
                if kind == "run":
                    observations.append((s, r, f, spec["arm"], spec["mirror"], parts))
        if not s:
            conditional |= diagnostics(root, diag, vertices, plans)
        receipt = one(root / "end.gz")
        wall = receipt["end"]
        check(natural(wall) and prev[0] <= wall, f"s{s} receipt")
        same(receipt, dict(session=s, batch=common["batch"], end=wall, error=None), f"s{s} end")

    rows = []
    for r, f, s, m in product(RULES, FLOWS, SESSIONS, (0, 1)):
        for j in range(1, len(plans[r, f]) + 1):
            key = r, f, s, m, j
            (u, nu), (k, nk) = (pairs[key][b] for b in "UK")
            rows.append([*key, u, k, nu, nk])
    return estimate(observations, source, conditional), rows


def verify(folder, out, formal=False):
    from .origin import bind
    from experiments.E024.strict import files

    source = bind(folder, formal)
    metrics, pairs = rebuild(folder, source)
    same(decode((out / "metrics.json").read_text()), metrics, "independent estimands")
    got = exact(out / "pairs.gz", len(pairs), list)
    for row, expected in zip(got, pairs, strict=True):
        same(row, expected, f"paired step {expected[:5]}")
    receipt = dict(
        status="complete",
        source=source,
        primary=metrics["primary"],
        conditional=metrics["conditional"],
        metrics=sha(out / "metrics.json"),
        pairs=sha(out / "pairs.gz"),
        raw=digest(files(folder)),
    )
    same(decode((out / "summary.json").read_text()), receipt, "summary and raw binding")
    return metrics


if __name__ == "__main__":
    record = verify(Path(sys.argv[1]), Path(sys.argv[2]), "--formal" in sys.argv[3:])
    print("paired CPU audit", record["source"], record["primary"], record["conditional"])
