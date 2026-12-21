"""Offline fixed-price reachability. The public policy never imports this module."""

from functools import cache
from itertools import product
from fractions import Fraction
from hashlib import sha256
import sys
from pathlib import Path
from experiments.E012.adapter import requests
from experiments.E012.codec import pack, unpack, canonical
from experiments.E013.work import E12, read, save, FLOWS

DRAFT = (4902, 4888, 4876, 4920)
ARR = (0, 0, 6000, 11000)
TERMS = {
    "equal": [(14000, 6000)] * 4,
    "tiered": [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)],
}


@cache
def inputs(flow):
    return [
        dict(x, arrival_us=ARR[i])
        for i, x in enumerate(
            sorted((z for z in all_requests() if z["id"][:3] == flow), key=lambda t: t["id"])
        )
    ]


@cache
def all_requests():
    return list(requests(E12 / "trace"))


@cache
def moves(limits):
    return tuple(g for g in product(*(range(1, n + 1) for n in limits)) if sum(g) <= 4)


@cache
def subset_table():
    # A second route: literal subsets of the archived integer edges, including
    # zero mass. Advance only down selected matching paths, using actual IDs.
    answers = {t["id"]: t["tokens"] for t in read(E12 / "trace/targets.jsonl.gz")}
    table = {}
    for t in read(E12 / "trace/trees.jsonl.gz"):
        i = t["id"]
        n = len(t["prefix"])
        truth = answers[i]
        if truth[:n] != t["prefix"] or 0 in truth or len(truth) != 12:
            raise ValueError("target")
        paths = [tuple(q["branch"] + [e["id"]]) for q in t["queries"] for e in q["edges"]]
        options = set()
        for bits in range(1 << len(paths)):
            chosen = {p for j, p in enumerate(paths) if bits >> j & 1}
            if len(chosen) > 2 or any(p[:-1] and p[:-1] not in chosen for p in chosen):
                continue
            k = 0
            while n + k < 12:
                k += 1
                if tuple(truth[n : n + k]) not in chosen:
                    break
            options.add((k, 1 + len(chosen)))
        if (i, n) in table:
            raise ValueError("duplicate root")
        table[i, n] = options
    return table


@cache
def alternatives(flow, roots):
    costs = []
    limits = []
    for i, n in roots:
        req = inputs(flow)[i]
        target = req["private_target"]
        h = max([0] + [len(p) - n for p in req["drafts"][target[:n]] if target.startswith(p)])
        limits.append(min(3, 12 - n, 1 + h))
        costs.append(subset_table()[req["id"], n])
    analytic = moves(tuple(limits))
    actual = {tuple(v[0] for v in picks) for picks in product(*costs) if sum(v[1] for v in picks) <= 4}
    if set(analytic) != actual:
        raise ValueError(("subset mismatch", roots))
    return analytic


@cache
def transitions(flow, x, arrived):
    active = [j for j, n in enumerate(x) if 0 < n < 12]
    ready = [j for j in range(arrived) if x[j] == 0]
    edges = []
    for a in range(int(not active), min(2 - len(active), len(ready)) + 1):
        who = tuple(sorted(active + ready[:a]))
        for g in alternatives(flow, tuple((i, x[i]) for i in who)):
            y = list(x)
            for i, k in zip(who, g):
                y[i] += k
            edges.append((tuple(y), who, a))
    return edges


@cache
def solve(flow, d, goal):
    # No queue can run dry before all arrivals on this grid. The level
    # determines time exactly. A different missed prefix is a different state.
    dt = d + 5000
    if dt < 6000:
        raise ValueError("arrival regime")
    deadlines = [[ARR[j] + f + k * p for k in range(12)] for j, (f, p) in enumerate(TERMS[goal])]
    levels = [{((0,) * 4, 0): None}]
    counts = []
    terminals = []
    links = 0
    digest = sha256()
    for turn in range(49):
        layer = levels[-1]
        if not layer:
            break
        counts.append(len(layer))
        digest.update(canonical(sorted(layer)).encode())
        t = turn * dt
        arrived = sum(a <= t for a in ARR)
        nxt = {}
        for state in layer:
            x, b = state
            if x == (12,) * 4:
                terminals.append((turn, b))
                continue
            for y, who, a in transitions(flow, x, arrived):
                links += 1
                bits = b
                for i in who:
                    if t + dt > deadlines[i][x[i]]:
                        bits |= 1 << i
                nxt.setdefault((y, bits), (state, who, a))
        levels.append(nxt)
    fastest = min(terminals, key=lambda v: (v[0], v[1].bit_count(), v[1]))
    best = min(terminals, key=lambda v: (v[1].bit_count(), v))

    def path(last):
        n, b = last
        current = ((12,) * 4, b)
        chain = []
        for step in range(n, 0, -1):
            old, who, a = levels[step][current]
            x = old[0]
            y = current[0]
            tokens = [unpack(inputs(flow)[i]["private_target"][x[i] : y[i]]) for i in who]
            chain.append(
                dict(
                    admit=a,
                    who=list(who),
                    gain=list(map(len, tokens)),
                    tokens=tokens,
                    end=step * dt,
                    missed=current[1],
                )
            )
            current = old
        return chain[::-1]

    n = fastest[0]
    return dict(
        flow=flow,
        d=d,
        goal=goal,
        states=sum(counts),
        levels=counts,
        edges=links,
        sha256=digest.hexdigest(),
        terminal_count=len(terminals),
        turns=n,
        drain=n * dt,
        on_time=4 - best[1].bit_count(),
        tie_D=str(Fraction(120000, n) - 5000),
        fast=path(fastest),
        slo=path(best),
    )


def force(record, kind):
    from specsim.online import simulate
    from specsim.budget import Pick

    plan = record[kind]
    admissions = iter(row["admit"] for row in plan)
    choices = iter(plan)
    flow = record["flow"]

    def choose(view):
        step = next(choices)
        if [o.arrival for o in view.offers] != step["who"]:
            raise ValueError("members")
        for o, tokens in zip(view.offers, step["tokens"], strict=True):
            for j in range(1, len(tokens)):
                path = o.root + pack(tokens[:j])
                match = [v for v in o.options if v.node.path == path]
                if len(match) != 1:
                    raise ValueError("missing witness")
                yield Pick(match[0], 2)

    reg = []
    log = simulate(
        inputs(flow),
        m=2,
        d=record["d"],
        v={"kind": "fixed", "us": 5000},
        selector=choose,
        batch_budget=4,
        admission=lambda v: next(admissions),
        registrations=reg,
    )
    if len(reg) != 2 * len(plan):
        raise ValueError("calls")
    counts = [0] * 4
    b = 0
    for j, row in enumerate(plan, 1):
        events = [e for e in log if e["step"] == j]
        work = [e for e in events if e["event"] == "start"]
        if (
            [e["stage"] for e in work] != ["D", "V"]
            or work[0]["t_us"] + record["d"] != work[1]["t_us"]
            or work[1]["t_us"] + 5000 != row["end"]
        ):
            raise ValueError("time")
        commits = sorted([e for e in events if e["event"] == "commit"], key=lambda e: e["request_id"])
        if [e["request_id"] for e in commits] != [flow + "ABCD"[i] for i in row["who"]]:
            raise ValueError("commit identities")
        for e, i, n, tokens in zip(commits, row["who"], row["gain"], row["tokens"], strict=True):
            if e["t_us"] != row["end"] or unpack("".join(e["tokens"])) != tokens or len(tokens) != n:
                raise ValueError("progress")
            f, p = TERMS[record["goal"]][i]
            if e["t_us"] > ARR[i] + f + counts[i] * p:
                b |= 1 << i
            counts[i] += n
        if b != row["missed"]:
            raise ValueError("mask")
    if (
        counts != [12] * 4
        or (kind == "fast" and log[-1]["t_us"] != record["drain"])
        or (kind == "slo" and 4 - b.bit_count() != record["on_time"])
    ):
        raise ValueError("terminal")
    return sha256(canonical([log, reg]).encode()).hexdigest()


def verify(records):
    seen = set()
    for rec in records:
        key = rec["flow"], rec["d"], rec["goal"]
        if key in seen:
            raise ValueError("duplicate certificate")
        seen.add(key)
        oracle = solve(*key)
        for k in oracle:
            if k not in ("fast", "slo") and oracle[k] != rec[k]:
                raise ValueError(k)
        for name in ["fast", "slo"]:
            h = force(rec, name)
            if "receipts" in rec and h != rec["receipts"][name]:
                raise ValueError("forced receipt")


def verify_full(records):
    records=list(records)
    keys={(f"S{i:02}",d,g) for i in range(1,9) for d in (4902,4876,4888,4920) for g in ("equal","tiered")}
    try:
        if len(records)!=len(keys) or {(x["flow"],x["d"],x["goal"]) for x in records}!=keys:
            raise ValueError("incomplete certificates")
        for r in records:
            if set(r["receipts"])!={"fast","slo"} or set(r)!=set(solve(r["flow"],r["d"],r["goal"]))|{"receipts"}:
                raise ValueError("missing receipt")
        verify(records)
    except (KeyError, TypeError, IndexError, StopIteration) as e:
        raise ValueError("broken certificate") from e


def main(path):
    from specsim.online import simulate

    out = []
    ar = {g: [] for g in TERMS}
    for f in FLOWS:
        log = simulate(
            inputs(f), m=2, mode="ar_single", v={"kind": "fixed", "us": 5000}, admission="fill"
        )
        assert log[-1]["t_us"] == 120000 and sum(e["event"] == "start" for e in log) == 24
        for g, terms in TERMS.items():
            mask = 0
            for e in log:
                if e["event"] == "commit":
                    i = "ABCD".index(e["request_id"][-1])
                    if e["t_us"] > ARR[i] + terms[i][0] + (len(e["prefix"]) - 1) * terms[i][1]:
                        mask |= 1 << i
            ar[g].append(4 - mask.bit_count())
    print("AR fill", ar)
    for d in DRAFT:
        for goal in TERMS:
            trials = []
            for flow in FLOWS:
                r = solve(flow, d, goal)
                trials.append(dict(r, receipts={k: force(r, k) for k in ("fast", "slo")}))
            print(
                d,
                goal,
                [r["turns"] for r in trials],
                [r["on_time"] for r in trials],
                sum(r["states"] for r in trials),
                flush=True,
            )
            out.extend(trials)
    save(path, out)
    verify_full(read(path))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
