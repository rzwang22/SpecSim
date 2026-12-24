# Versioned from E023/reader.py, preserving its separate execution semantics.
"""Production re-execution using the measured returns and the original FIFO executor."""

from statistics import median
from experiments.E020.wall import flow
from experiments.E021.metrics import account
from experiments.E021.strict import feasible
from experiments.E022.format import fields, require, same, array, span
from experiments.E022.reader import inputs, clock, profile, inside
from experiments.E023.integrity import exact, one, digest
from experiments.E023.entry import Table, bind
from experiments.E023.population import mapping


def receipt(r, tag, p, uid):
    f, a, n = tag
    rule, expected = bind(f, Table(p["tables"][a]), lambda: 0)
    expected.update(arm=a, uid=uid, sources=mapping(f))
    del expected["entry"]
    fields(r, "body window entry forwards keys elapsed " + " ".join(expected))
    same({k: r[k] for k in expected}, expected, "binding")
    return rule


def inspect_run(r, tag, p, uid, prev, den, short=False):
    f, a, n = tag
    choice = receipt(r, tag, p, uid)
    x = r["body"]
    fields(x, "flow arm rep den origin end rounds idle seen admit tokens delivery")
    outer = r["window"]
    end = clock(outer, prev)
    same(x["origin"], outer[0], "origin")
    span(outer[0], *array(r["entry"], 2), x["rounds"][0]["boundary"], x["end"], end[0])
    array(r["forwards"])
    times = [outer[0]]
    where = f"s{uid[0]}/{uid[1]}.gz {uid} {tag} idle"
    idle = []
    for pos, pair in enumerate(array(x["idle"])):
        require(
            type(pair) is list
            and len(pair) == 2
            and all(type(t) is int for t in pair)
            and 0 <= pair[0] < pair[1],
            f"{where}[{pos}]",
        )
        idle.append(pair)
    idle.reverse()
    net = []
    for idx, o in enumerate(array(x["rounds"]), 1):
        fields(o, "boundary slots mode scheduled d v out commit end")
        if idle and idle[-1][0] <= o["boundary"]:
            l, u = array(idle.pop(), 2)
            pos = len(x["idle"]) - len(idle) - 1
            deadline = next((t for t in (6000, 11000) if (l - x["origin"]) * 5000 < t * den), None)
            previous = x["rounds"][idx - 2]
            require(
                idx > 1
                and times[-1] <= l < u <= o["boundary"]
                and deadline is not None
                and (u - x["origin"]) * 5000 >= deadline * den
                and all(
                    (i is None or x["tokens"][i][-1] == 0 or len(x["delivery"][i]) == 12)
                    for i in previous["slots"]
                ),
                f"{where}[{pos}]",
            )
            times.extend([l, u, u])
        times.extend([o["boundary"], o["scheduled"]])
        if o["d"] is not None:
            d = o["d"]
            fields(d, "edges ns start done split selected choice")
            times.extend([d[k] for k in ("start", "done", "split", "selected")])
            net.append((idx, "D1", d))
        v = o["v"]
        fields(v, "start done ns paths pred")
        times.extend([v["start"], v["done"], o["commit"], o["end"]])
        net.append((idx, "V", v))
    span(*times)
    require(not idle, f"{where}[{len(x['idle']) - len(idle)}]")
    require(len(net) == len(r["forwards"]), "work count")
    calls = iter(zip(net, r["forwards"]))
    ticks = iter(times)
    cur = outer[:3]
    physical = []

    def respond(stage, rows):
        nonlocal cur
        (j, s, work), win = next(calls)
        try:
            same(s, stage, "mode")
            spec = [[v, []] for v in rows] if s == "D1" else [[v["x"], v["paths"]] for v in rows]
            head = len(rows) * max(len(x) + len(path) for x, path in spec)
            cur = inside(work["ns"], work["start"], work["done"], win, cur, head)
            physical.append([j, s, digest(["pythia-e012-fp32-eager-noKV-layout13-v1", s, spec])])
            if s == "D1":
                ret = work["edges"]
                for pair in array(ret, len(rows)):
                    (t, u), (y, w) = array(pair, 2)
                    require(
                        type(t) is type(y) is int
                        and t != y
                        and 0 <= min(t, y)
                        and max(t, y) < 50277
                        and feasible(u, w),
                        "Top-2",
                    )
            else:
                ret = work["pred"]
                for pred, (_, path) in zip(array(ret), spec, strict=True):
                    require(
                        all(type(t) is int and 0 <= t < 50277 for t in array(pred, len(path) + 1)),
                        "tokens",
                    )
            return ret, work["ns"]
        except Exception as e:
            raise ValueError(f"round {j} {s}: {e}") from e

    replay = flow(
        f,
        choice,
        n,
        den,
        {i: inputs()[1][v]["ids"] for i, v in mapping(f).items()},
        respond,
        ticks.__next__,
    )
    require(next(ticks, None) is next(calls, None) is None, "trailing")
    for j, (obs, gold) in enumerate(zip(x["rounds"], replay["rounds"], strict=True), 1):
        for k in gold:
            same(obs[k], gold[k], f"round {j} {k}")
    same(x, replay, "flow")
    for lo, hi in zip(cur, end):
        if lo is not None:
            span(lo, hi)
    same(r["keys"], physical, "physical keys")
    same(r["elapsed"], end[0] - outer[0], "elapsed")
    return end, dict(cost=account(r), keys=physical)


def parse(z, p, prev, s=1, attempt=1, failed=False):
    names = "seed attempt cal runs"
    names += " session start"
    same([z["seed"], z["attempt"]], [p["seed"], attempt], "attempt")
    same(z["session"], s, "session")
    span(prev[0], z["start"])
    prev = [z["start"], *prev[1:]]
    if failed:
        names += " error stopped"
        names += " point"
        same(z["error"], "OSError", "reason")
    cal, _, gold = inputs()
    rows = array(z["cal"])
    runs = array(z["runs"])
    frozen = "freeze" in z or "den" in z
    if frozen:
        names += " den freeze"
    fields(z, names)
    require(
        (not failed and len(runs) == len(p["order"]) and frozen)
        or (failed and len(runs) < len(p["order"])),
        "completion",
    )
    require(len(rows) <= 425 and (len(rows) == 425 or not frozen) and (not runs or frozen), "prefix")
    order = [(idx, k) for idx, keys in enumerate(p["cal"]) for k in keys]
    values = {k: [] for k in cal}
    for j, u in enumerate(rows):
        name, idx, start, end, ans, ns, win = array(u, 7)
        rep, k = order[j]
        same([name, idx, ans], [k, rep, gold[k]], f"cal[{j}]")
        prev = inside(ns, start, end, win, prev, len(cal[k]) * max(len(x) for x, _ in cal[k]))
        values[k].append(ns["total"])
    out = []
    if frozen:
        den = median(map(median, values.values()))
        same(z["den"], den, "den")
        span(prev[0], z["freeze"])
        prev = [z["freeze"], *prev[1:]]
        for j, r in enumerate(runs):
            try:
                prev, rec = inspect_run(
                    r, p["order"][j], p, [s, p["seed"], attempt, j], prev, den, failed
                )
            except Exception as exc:
                raise ValueError(f"runs[{j}] {exc}") from exc
            out.append(rec)
    if failed:
        same(
            z["point"],
            ["run", len(runs)] if frozen else ["freeze", 0] if len(rows) == 425 else ["cal", len(rows)],
            "point",
        )
        span(prev[0], z["stopped"])
        prev = [z["stopped"], *prev[1:]]
    return prev, out


def prefix(z, p, prev, s=1, attempt=1):
    try:
        return parse(z, p, prev, s, attempt, True)[0]
    except Exception as e:
        raise ValueError(f"failed-{p['seed']}-{attempt}.gz: {e}") from e


def sessions(folder, plans, plan_sha):
    require(
        {d.name for d in folder.iterdir()} == {f"s{s}" for s in range(1, len(plans) + 1)},
        "session coverage",
    )
    pids = set()
    first = None
    for sess in plans:
        s = sess["session"]
        base = folder / f"s{s}"
        meta = one(base / "launch.gz")
        env = one(base / "env.gz")
        end = one(base / "end.gz")
        fields(meta, "start session pid revision tree profile plan")
        fields(end, "end error attempts")
        same([meta["session"], meta["plan"]], [s, plan_sha], "launch.gz")
        span(meta["start"])
        for k in ["tree", "revision"]:
            require(
                type(meta[k]) is str
                and len(meta[k]) == 40
                and all(t in "abcdef0123456789" for t in meta[k]),
                k,
            )
        if first is None:
            first = [env, meta["revision"], meta["tree"]]
        same(first, [env, meta["revision"], meta["tree"]], "session environment")
        pid = meta["pid"]
        require(type(pid) is int and pid > 0 and pid not in pids, "pid")
        pids.add(pid)
        try:
            prev = profile(meta["profile"], env, meta["start"])
        except Exception as e:
            raise ValueError(f"s{s}/launch.gz or env.gz: {e}") from e
        planned = {str(p["seed"]) for p in sess["blocks"]}
        require(
            end["error"] is None and type(end["attempts"]) is dict and set(end["attempts"]) == planned,
            "incomplete session or attempts",
        )
        names = {"launch.gz", "env.gz", "warm.gz", "end.gz"}
        for j, (r, (f, a)) in enumerate(
            zip(exact(base / "warm.gz", len(sess["warm"])), sess["warm"], strict=True)
        ):
            prev, _ = inspect_run(r, [f, a, -1], sess["blocks"][0], [s, 0, 1, j], prev, 7000000)
        for p in sess["blocks"]:
            b = p["seed"]
            num = end["attempts"][str(b)]
            require(type(num) is int and num in (1, 2), f"attempts {b}")
            if num == 2:
                fail = f"failed-{b}-1.gz"
                names.add(fail)
                prev = prefix(one(base / fail), p, prev, s)
            names.add(f"{b}.gz")
            z = one(base / f"{b}.gz")
            try:
                prev, runs = parse(z, p, prev, s, num)
            except Exception as e:
                raise ValueError(f"{b}.gz: {e}") from e
            yield z, runs
        span(prev[0], end["end"])
        require(names == {p.name for p in base.iterdir()}, f"s{s} unexplained attempt")
