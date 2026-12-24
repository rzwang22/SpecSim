"""Re-execute measured returns through FIFO. Publish only independently checked derived rows."""

from pathlib import Path
from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import zip_longest
from experiments.E013.work import save
from experiments.E021.metrics import windows
from experiments.E021.past import wire as numbers
from experiments.E022.analysis import person
from experiments.E023.post import changes, forecast, physical
from experiments.E023.integrity import publish, check, same, digest, sha, one, wire
from . import reader, protocol, schedule, analysis, people


def score(data, groups, work, counts):
    result = analysis.study(data, groups)
    w = result["main"]["W"]
    g = result["main"]["G"]
    changes = Counter(dict.fromkeys(["matched", "missing", "flip", "zero", "nonpositive"], 0))
    minimum = None
    events = []
    for x in work:
        if x[-1] is None:
            changes["missing"] += 1
            continue
        delta = x[-1] - x[12]
        v = analysis.swap(w, x[3], delta)
        changes["matched"] += 1
        changes["zero"] += v == 0
        changes["flip"] += v * g < 0
        changes["nonpositive"] += v <= 0
        if minimum is None or v < minimum[0]:
            minimum = [v, x[:8], delta]
        if v == 0 or v * g < 0:
            events.append([x[:8], delta, v])
    result["replace"] = dict(changes, minimum=minimum, events=events)
    result["decision"] = analysis.gate(result, counts, changes)
    return numbers(result)


def confirm(view, *inputs):
    same(score(*inputs), view, "production estimands")


def diagnostics(r):
    skip, bad = changes(r)
    steps = [o["d"]["choice"]["ids"] if o["d"] else None for o in r["body"]["rounds"]]
    plan, path = forecast(r["category"], r["chosen"])
    for name, seq, expected in [("key", r["keys"], plan), ("selection", steps, path)]:
        for idx, (a, b) in enumerate(zip_longest(seq, expected), 1):
            if a != b:
                bad.append([name, idx, None, a, b])
    return skip, bad, steps


def summarize(rows):
    totals = {}
    for a in schedule.ARMS:
        subset = [x for x in rows if x[5] == a]
        part = {}
        for k in subset[0][-1]:
            xs = [x[-1][k] for x in subset]
            part[k] = None if None in xs else F(sum(xs), 12)
        totals[a] = part
    return numbers(totals)


def process(folder, out, formal):
    source, raw = protocol.bind(folder, formal)
    seq = schedule.build()
    same(seq, list(protocol.exact(schedule.ROOT / "schedule.gz", 6)), "schedule")
    rows = []
    work = []
    bad = []
    people_rows = []
    observed = {}
    blocks = []
    skipped = 0
    count = Counter(dict.fromkeys("id ppm q key selection visited output".split(), 0))
    stream = reader.sessions(folder, seq, sha(protocol.FILE))
    for p, (z, res) in zip((b for s in seq for b in s["blocks"]), stream, strict=True):
        s, b = z["session"], p["seed"]
        blocks.append([s, b, z["attempt"], z["den"]])
        bank = {}
        for idx, ((f, a, n), r, v) in enumerate(zip(p["order"], z["runs"], res, strict=True)):
            skipped_here, errors, choices = diagnostics(r)
            skipped += skipped_here
            for e in errors:
                bad.append([s, b, f, a, n, *e])
                count[e[0]] += 1
            bank[f, a, n] = r, dict(v, actions=choices)
            observed.setdefault((s, f, n), {})[a] = (r["chosen"], r["elapsed"])
            dt = windows(r["window"])
            comp = {k: v["cost"][k] for k in ["T", "entry", "build", "select", "D1", "V", "residual"]}
            comp.update(thread=dt[1], process=dt[2], forward=sum(windows(t)[0] for t in r["forwards"]))
            rows.append(
                [
                    s,
                    b,
                    z["attempt"],
                    idx,
                    f,
                    a,
                    n,
                    r["chosen"],
                    z["den"],
                    r["table"],
                    r["elapsed"],
                    comp,
                ]
            )
        for (f, a, n), (r, v) in bank.items():
            work.extend(physical(s, b, f, a, n, r, v, bank[f, a, 1 - n]))
            if a == "T":
                for i, k in sorted(r["sources"].items()):
                    who = [s, b, f, n, i, k]
                    outrows = {}
                    for role in schedule.ARMS:
                        q = bank[f, role, n][0]
                        outrows[role] = [q["chosen"], numbers(person(q["body"], i))]
                    people_rows.append([who, outrows])
    check(len(rows) == 6624 and len(people_rows) == 4416, "coverage")
    groups = {f: d["group"] for f, d in schedule.train()["rows"].items()}
    stats = score(observed, groups, work, count)
    ok = stats["decision"]["valid"]
    harm = numbers(people.summary(people_rows))
    for name, vals in [
        ("prices", rows),
        ("work", work),
        ("requests", people_rows),
        ("differences", bad),
    ]:
        save(out / (name + ".gz"), vals)
    result = dict(
        status="complete" if ok else "incomparable",
        source=source,
        raw=digest(raw),
        blocks=blocks,
        primary=stats["main"]["G"] if ok else None,
        performance=stats,
        unvisited=skipped,
        errors=count,
        calls=Counter(w[6] for w in work),
        timing=summarize(rows),
        harm=harm,
    )
    (out / "summary.json").write_bytes(wire(result) + b"\n")
    return result


def transact(out, build, inspect):
    def generate(tmp):
        r = build(tmp)
        if r["status"] == "incomparable":
            inspect(tmp)
        return r

    result = publish(out, generate, inspect)
    if result["status"] in ("missing", "invalid"):
        result["primary"] = None
        (out / "summary.json").write_bytes(wire(result) + b"\n")
    return result


def post(src, out, formal=False):
    import subprocess, sys

    def verify(tmp):
        subprocess.run(
            [
                sys.executable,
                "-S",
                "-m",
                "experiments.E024.audit",
                src,
                tmp,
                *(["--formal"] if formal else []),
            ],
            check=True,
        )

    return transact(out, lambda tmp: process(src, tmp, formal), verify)
