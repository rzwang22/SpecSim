"""Input reference: stdlib only. Derive FIFO and greedy output from observations."""

from functools import cache
from pathlib import Path
from hashlib import sha256
import math
from experiments.E018.options import options
from experiments.E018.inspection import roots
from experiments.E014.reference import pack
from .format import fields, require, same, array, span, read, one, decode, canon


@cache
def inputs():
    base = Path("results/E019")
    t = {r["id"]: r for r in read(base / "trace.gz")}
    work = one(base / "work.gz")
    return t, work["cal"], roots(work)


def bracket(w, last):
    a, b, c, d, e, f = array(w, 6)
    span(last[0], a, f)
    for j, start, end in ((1, b, e), (2, c, d)):
        if last[j] is None:
            require(start is end is None, "unavailable clock")
        else:
            span(last[j], start, end)
    return [f, e, d]


def profile(pr, env, start):
    fields(pr, "clocks empty")
    fields(pr["clocks"], "perf_counter thread_time process_time")
    last = []
    for k in ["perf_counter", "thread_time", "process_time"]:
        clock = pr["clocks"][k]
        if k != "perf_counter" and clock is None:
            last.append(None)
            continue
        fields(clock, "resolution monotonic adjustable")
        r = clock["resolution"]
        require(
            type(r) in [int, float]
            and 0 < r < math.inf
            and clock["monotonic"] is True
            and type(clock["adjustable"]) is bool,
            k + " clock",
        )
        last.append(0 if last else start)
    for win in array(pr["empty"], 128):
        last = bracket(win, last)
    fixed = {
        "python": "3.12.13",
        "device": "cpu",
        "clock": "perf_counter_ns",
        "interop": 1,
        "threads": 1,
        "kv": False,
        "attn": "eager",
        "dtype": "float32",
        "deterministic": True,
    }
    for k in ("machine", "release", "system"):
        require(type(env.get(k)) is str and env[k].strip(), k)
        fixed[k] = env[k]
    fixed["versions"] = {}
    for line in Path("experiments/E012/collect.lock").read_text().splitlines():
        if "==" in line:
            name, version = line.split()[0].split("==")
            fixed["versions"][name] = version
    same(env, fixed, "environment")
    return last


def network(batch, u, t, start, end, prev):
    fields(u, "head read forward total calls")
    require(all(type(z) is int and z >= 1 for z in u.values()), "ns")
    v = bracket(t, prev)
    span(prev[0], start, t[0], v[0], v[0] + u["read"], end)
    same(
        [u["head"], u["forward"], u["calls"]],
        [len(batch) * max(len(x) + len(p) for x, p in batch), v[0] - t[0], 1],
        "work",
    )
    require(u["read"] + u["forward"] <= u["total"] <= end - start, "work span")
    return [end, *v[1:]]


def stream(x, f, rule, n, den, wins, prev):
    fields(x, "flow arm rep den origin end rounds idle seen admit delivery tokens")
    same([x["flow"], x["arm"], x["rep"], x["den"]], [f, rule, n, den], "stream identity")
    source = inputs()[0]
    names = [f + c for c in "ABCD"]
    todo = dict(zip(names, (0, 0, 6000, 11000)))
    slots = [None, None]
    queue = []
    first, admit = {}, {}
    emitted = {i: [] for i in names}
    deliver = {i: [] for i in names}
    end = x["origin"]
    idle = iter(array(x["idle"]))
    interval = next(idle, None)
    actions = []
    jobs = []
    amounts = dict.fromkeys(("D1", "V", "build", "select"), 0)
    diffs = []
    ignored = 0

    def observe(stage, rec, batch, j):
        nonlocal prev
        u = rec["ns"]
        prev = network(batch, u, wins[len(jobs)], rec["start"], rec["done"], prev)
        sha = sha256(canon(["pythia-e012-fp32-eager-noKV-layout13-v1", stage, batch])).hexdigest()
        jobs.append([j, stage, sha])
        amounts[stage] += u["total"]

    def note(kind, j, i, a, b):
        if a != b:
            diffs.append([kind, j, i, a, b])

    for j, o in enumerate(array(x["rounds"]), 1):
        try:
            fields(o, "boundary scheduled slots commit end d v mode out")
            t = o["boundary"]
            if interval is not None and interval[0] <= t:
                left, right = array(interval, 2)
                span(end, left, right, t)
                require(
                    todo
                    and not queue
                    and not any(slots)
                    and (left - x["origin"]) * 5000
                    < next(iter(todo.values())) * den
                    <= (right - x["origin"]) * 5000,
                    "spurious idle",
                )
                interval = next(idle, None)
            for i, k in list(todo.items()):
                if (t - x["origin"]) * 5000 >= k * den:
                    queue.append(i)
                    first[i] = t
                    del todo[i]
            for idx in (0, 1):
                if slots[idx] is None and queue:
                    slots[idx] = i = queue.pop(0)
                    admit[i] = t
            same(o["slots"], slots, "slot")
            active = [i for i in slots if i]
            require(active, "empty group")
            context = {i: source[i]["ids"] + emitted[i] for i in active}
            draft = rule == "L" or (
                rule == "IT" and j > 1 and any(len(emitted[i]) < 11 for i in active)
            )
            d, v = o["d"], o["v"]
            same([o["mode"], d is not None], ["L" if draft else "A", draft], "mode")
            span(end, t, o["scheduled"])
            ready = o["scheduled"]
            paths = {i: [] for i in active}
            if draft:
                fields(d, "edges ns start done split selected choice")
                span(ready, d["start"], d["done"], d["split"], d["selected"])
                ready = d["selected"]
                amounts["build"] += d["split"] - d["done"]
                amounts["select"] += ready - d["split"]
                observe("D1", d, [[context[i], []] for i in active], j)
                states = {}
                for i, edges in zip(active, array(d["edges"]), strict=True):
                    for edge in array(edges, 2):
                        token, ppm = array(edge, 2)
                        require(
                            type(token) is type(ppm) is int
                            and 0 <= token < 50277
                            and 0 <= ppm <= 1000000,
                            "candidate",
                        )
                    (a, u), (b, z) = edges
                    require(a != b and u >= z and u + z <= 1000000 and u + 50276 * z > 949723, "mass")
                    state = emitted[i]
                    pos = len(state)
                    if source[i]["tokens"][:pos] == state and pos < len(source[i]["draft"]):
                        gold = sorted(source[i]["draft"][pos]["edges"], key=lambda e: e["rank"])
                        for (token, ppm), ref in zip(edges, gold, strict=True):
                            note("id", j, i, token, ref["id"])
                            note("ppm", j, i, ppm, ref["u"])
                            note("q", j, i, ppm // 1000, ref["u"] // 1000)
                    states[i] = (
                        pack(state),
                        len(context[i]),
                        {pack(state + [k]): s // 1000 for k, s in edges},
                    )
                win = options(states, 1994)[0]
                same(d["choice"], win, "winner")
                for i, path in win["ids"]:
                    paths[i].append([0 if path[-1] == "␃" else ord(path[-1]) - 0xF0000])
            actions.append(d["choice"]["ids"] if draft else None)
            fields(v, "ns start done paths pred")
            span(ready, v["start"], v["done"], o["commit"], o["end"])
            same(v["paths"], list(paths.values()), "selected rows")
            observe("V", v, [[context[i], paths[i]] for i in active], j)
            result = []
            for i, rows in zip(active, array(v["pred"]), strict=True):
                require(
                    all(type(q) is int and 0 <= q < 50277 for q in array(rows, len(paths[i]) + 1)),
                    "vocab",
                )
                children = {k[0]: a for k, a in zip(paths[i], rows[1:])}
                hit = [rows[0]]
                if rows[0] in children and rows[0] != 0 and len(emitted[i]) < 11:
                    hit.append(children[rows[0]])
                ignored += len(rows) - len(hit)
                for word in hit:
                    at = len(emitted[i])
                    target = source[i]["tokens"]
                    if target[:at] == emitted[i] and at < len(target):
                        note("visited", j, i, word, target[at])
                    emitted[i].append(word)
                    deliver[i].append(o["commit"])
                if hit[-1] == 0 or len(emitted[i]) == 12:
                    slots[slots.index(i)] = None
                result.append(hit)
            same(result, o["out"], "output")
            end = o["end"]
        except Exception as exc:
            raise ValueError(f"round {j}: {exc}") from exc
    require(
        not todo and not queue and not any(slots) and not interval and next(idle, None) is None,
        "unfinished",
    )
    same(
        [x[k] for k in ("seen", "admit", "tokens", "delivery", "end")],
        [first, admit, emitted, deliver, end],
        "delivery",
    )
    for i in names:
        note("output", 0, i, emitted[i], source[i]["tokens"])
    require(len(jobs) == len(wins), "windows")
    return prev, dict(cost=amounts, keys=jobs, bad=diffs, unvisited=ignored, actions=actions)


def inspect_run(r, tag, p, uid, last, den, partial):
    f, a, n = tag
    modern = "tables" in p
    attrs = "arm category chosen body entry window forwards lookups"
    if modern:
        attrs += " reads uid table"
        t = p["tables"][a]
        rule = t[f]
        same(
            [r["reads"], r["uid"], r["table"]],
            [[[f, rule]], uid, sha256(canon(t)).hexdigest()],
            "lookup binding",
        )
    else:
        rule = (
            a
            if a != "H"
            else decode(Path("experiments/E021/plan.json").read_bytes())["mapping"]["two"][f]
        )
    sealed = modern or not partial or "keys" in r or "elapsed" in r
    fields(r, attrs + (" keys elapsed" if sealed else ""))
    same(
        [r["category"], r["chosen"], r["arm"], r["lookups"]],
        [f, rule, a, 1 if modern or a == "H" else 0],
        "receipt",
    )
    outer = r["window"]
    end = bracket(outer, last)
    x = r["body"]
    left, right = array(r["entry"], 2)
    span(x["origin"], left, right, x["rounds"][0]["boundary"], x["end"], end[0])
    same(outer[0], x["origin"], "origin")
    current, result = stream(x, f, rule, n, den, array(r["forwards"]), outer[:3])
    for i in range(3):
        if end[i] is not None:
            span(current[i], end[i])
    length = end[0] - x["origin"]
    if sealed:
        same([r["keys"], r["elapsed"]], [result["keys"], length], "work ledger")
    cost = result["cost"]
    cost["entry"] = right - left
    cost["residual"] = length - sum(cost.values())
    require(cost["residual"] >= 0, "accounting")
    cost["T"] = length
    return end, result


def parse(z, p, prev, s, n, partial):
    modern = "tables" in p
    b = p["seed"]
    frozen = "den" in z
    spec = "seed attempt cal runs"
    if frozen:
        spec += " den freeze"
    if partial:
        spec += " stopped error"
    if modern:
        spec += " start session" + (" point" if partial else "")
    fields(z, spec)
    same([z["seed"], z["attempt"]], [b, n], "attempt")
    if modern:
        same(z["session"], s, "session")
        span(prev[0], z["start"])
        prev = [z["start"], *prev[1:]]
    cal, ans = inputs()[1:]
    records = array(z["runs"])
    raw = array(z["cal"])
    require(len(raw) <= 425 and (frozen or not records), "prefix")
    if partial:
        require(len(records) < 64 and z["error"] == "OSError", "retry eligibility")
        if modern:
            point = (
                ["cal", len(raw)]
                if len(raw) < 425
                else ["run", len(records)]
                if frozen
                else ["freeze", 0]
            )
            same(point, z["point"], "failure location")
    else:
        require(len(records) == 64 and frozen, "incomplete")
    values = {k: [] for k in cal}
    for j, row in enumerate(raw):
        name, rep, start, end, pred, ns, window = array(row, 7)
        h, i = divmod(j, 85)
        key = p["cal"][h][i]
        same([name, rep, pred], [key, h, ans[key]], f"cal[{j}]")
        prev = network(cal[key], ns, window, start, end, prev)
        values[key].append(ns["total"])
    runs = []
    if frozen:
        require(len(raw) == 425, "calibration")
        den = sorted(sorted(v)[2] for v in values.values())[42]
        same(z["den"], den, "median")
        span(prev[0], z["freeze"])
        prev = [z["freeze"], *prev[1:]]
        for idx, rec in enumerate(records):
            try:
                prev, item = inspect_run(rec, p["order"][idx], p, [s, b, n, idx], prev, den, partial)
            except Exception as exc:
                raise ValueError(f"runs[{idx}]: {exc}") from exc
            runs.append(item)
    if partial:
        span(prev[0], z["stopped"])
        prev[0] = z["stopped"]
    return prev, runs


def prefix(z, p, prev, s=1, attempt=1):
    try:
        return parse(z, p, prev, s, attempt, True)[0]
    except Exception as exc:
        raise ValueError(f"failed-{p['seed']}-{attempt}.gz: {exc}") from exc


def sessions(folder, plans, plan_sha, legacy=False):
    import re

    names = {d.name for d in folder.iterdir()}
    processes = set()
    version = None
    for p in plans:
        s = p["session"]
        d = folder / f"s{s}"
        names.remove(d.name)
        receipt = one(d / "end.gz")
        fields(receipt, "error attempts end")
        require(receipt["error"] is None, "incomplete session")
        log = receipt["attempts"]
        require(
            type(log) is dict and set(log) == {str(b["seed"]) for b in p["blocks"]}, "attempt inventory"
        )
        expected = {"warm.gz", "launch.gz", "env.gz", "end.gz"}
        for key, times in log.items():
            require(type(times) is int and times in [1, 2], key)
            expected.add(key + ".gz")
            if times > 1:
                expected.add(f"failed-{key}-1.gz")
        require(expected == {f.name for f in d.iterdir()}, f"s{s} files")
        meta = one(d / "launch.gz")
        fields(meta, "session start plan revision tree pid profile")
        same([s, plan_sha], [meta["session"], meta["plan"]], "plan")
        span(meta["start"])
        require(type(meta["pid"]) is int and meta["pid"] > 0 and meta["pid"] not in processes, "pid")
        processes.add(meta["pid"])
        for k in ("revision", "tree"):
            require(re.fullmatch("[0-9a-f]{40}", meta[k]), k)
        env = one(d / "env.gz")
        binding = [env, meta["revision"], meta["tree"]]
        version = version or binding
        same(binding, version, "versions")
        try:
            cursor = profile(meta["profile"], env, meta["start"])
        except Exception as exc:
            raise ValueError(f"s{s}/launch.gz env.gz: {exc}") from exc
        warm = read(d / "warm.gz")
        same(len(warm), len(p["warm"]), "warm length")
        for j, tag in enumerate(p["warm"]):
            cursor, _ = inspect_run(
                warm[j], [*tag, -1], p["blocks"][0], [s, 0, 1, j], cursor, 7000000, False
            )
        for spec in p["blocks"]:
            b = spec["seed"]
            for n in range(1, log[str(b)] + 1):
                partial = n < log[str(b)]
                path = d / (f"failed-{b}-{n}.gz" if partial else f"{b}.gz")
                try:
                    z = one(path)
                    cursor, records = parse(z, spec, cursor, s, n, partial)
                except Exception as exc:
                    raise ValueError(f"{path.name}: {exc}") from exc
                if not partial:
                    yield z, records
        span(cursor[0], receipt["end"])
    require(not names, "extra session")
