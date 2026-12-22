"""Preregistered paired estimands. Fixed winners are chosen across the supplied blocks."""

from fractions import Fraction as Q
from collections import defaultdict
from itertools import product
from experiments.E020.wall import parts
from .mapping import N, ARMS, FORECAST
from .schedule import ARMS4
from .scoring import compare
from .past import jobs


def avg(seq):
    seq = list(seq)
    return Q(sum(seq), len(seq))


def sign(x):
    return int(x > 0) - int(x < 0)


def gains(seq, flow_count=8):
    if not seq or any(
        set(x) != set(ARMS4) or any(type(t) not in (int, Q) or t < 0 for t in x.values()) for x in seq
    ):
        raise ValueError("cost domain")
    c = {k: avg(x[k] for x in seq) for k in ARMS4}
    winner = min(c["IT"], c["L"])
    g = winner - c["H"]
    oracle = avg(min(z["IT"], z["L"]) for z in seq)
    return dict(
        mean=c,
        G=g,
        relative=g / winner if winner else None,
        fixed=[a for a in ARMS[1:] if c[a] == winner],
        three=min(c[k] for k in ARMS) - c["H"],
        block_mean=oracle - c["H"],
        oracle_gap=winner - oracle,
        tie_fee=g / flow_count if g >= 0 else None,
        versus={k: c[k] - c["H"] for k in ARMS},
    )


def sla(seq, a, p, limit, cut, done):
    if len(seq) > limit or not done and len(seq) == limit and limit:
        raise ValueError("limit")
    late = [max(0, t - a - j * p) for j, t in enumerate(seq)]
    first = next((j for j, t in enumerate(late, 1) if t), None)
    if not limit:
        state = "zero"
    elif done:
        state = "late" if first else "pass"
    else:
        if not first and cut > a + p * len(seq):
            first = len(seq) + 1
        state = "censored_miss" if first else "unknown"
    return dict(first=first, state=state, late=late)


def person(x, i):
    j = "ABCD".index(i[-1])
    t = [
        (v - x["origin"]) * Q(5000, x["den"]) - (0, 0, 6000, 11000)[j]
        for v in [x["admit"][i], *x["delivery"][i]]
    ]
    wt, *d = t
    tier = [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)][j]
    return dict(
        wait=wt,
        ttft=d[0],
        response=d[-1],
        times=d,
        equal=sla(d, 14000, 6000, 12, d[-1], True),
        tiered=sla(d, *tier, 12, d[-1], True),
    )


def distribution(values):
    v = sorted(values)
    return [avg(v), v[(95 * len(v) - 1) // 100], max(v)]


def summarize(people):
    out = {}
    for arm in ARMS4:
        persons = list(people[arm].values())
        stats = {
            metric: distribution(p[metric] for p in persons) for metric in ("ttft", "response", "wait")
        }
        for k in ("equal", "tiered"):
            late = [u for p in persons for u in p[k]["late"]]
            stats[k] = dict(
                pass_n=sum(p[k]["state"] == "pass" for p in persons),
                positions=len(late),
                late_n=sum(u > 0 for u in late),
                late_sum=sum(late),
                peak=max(late),
            )
        out[arm] = dict(n=len(persons), **stats)
    return out


def changes(people):
    out = {}
    for arm in ARMS:
        p, h = people[arm], people["H"]
        if p.keys() != h.keys():
            raise ValueError("pair")
        rows = {}
        for metric in ("ttft", "response", "wait"):
            d = {i: q[metric] - p[i][metric] for i, q in h.items()}
            rows[metric] = dict(
                better=sorted(i for i, v in d.items() if v < 0),
                worse=sorted(i for i, v in d.items() if v > 0),
                harm=max([0, *d.values()]),
                worst=sorted(i for i, v in d.items() if v == max(d.values()) and v > 0),
            )
        for k in ("tiered", "equal"):
            was = {i for i in p if p[i][k]["state"] == "pass"}
            now = {i for i in h if h[i][k]["state"] == "pass"}
            rows[k] = dict(rescue=sorted(now - was), harm=sorted(was - now))
        out[arm] = rows
    return out


def account(r):
    d = parts(r["body"])
    dt = r["entry"][1] - r["entry"][0]
    total = r["window"][-1] - r["window"][0]
    other = d["other"] - dt + (total - d["T"])
    d.update(other=other, entry=dt, residual=d["residual"] - dt + (total - d["T"]), T=total)
    if min(d.values()) < 0 or total != sum(
        d[k] for k in ["D1", "build", "select", "V", "entry", "residual"]
    ):
        raise ValueError("accounting")
    return d


def diagnostics(c):
    header, *raw = FORECAST.read_text().splitlines()
    if header != "tariff\tblock\tflow\tA\tL\tIT":
        raise ValueError("header")
    panels = defaultdict(dict)
    for l in raw:
        k, b, f, *vs = l.split("\t")
        panel = panels[k + "-" + b]
        if f in panel:
            raise ValueError("duplicate")
        panel[f] = dict(zip(ARMS, map(int, vs), strict=True))
    out = {}
    for tag, table in panels.items():
        for opt in (ARMS[1:], ARMS):
            scores = [compare({k: table[f][k] for k in opt}, {k: c[f][k] for k in opt}) for f in N]
            out[tag + "/" + str(len(opt))] = dict(
                scores=scores,
                **{
                    k: sum(v[k] for v in scores)
                    for k in ("it_l_sign_hits", "arm_hits", "sign_n", "arm_n", "loss")
                },
            )
    return out


def panel(b, route):
    values = {}
    cost = defaultdict(list)
    persons = {a: {} for a in ARMS4}
    times = {}
    position = []
    for j, r in enumerate(b["runs"]):
        x = r["body"]
        a, f, n = r["arm"], x["flow"], x["rep"]
        if (f, a, n) in times or b["den"] != x["den"]:
            raise ValueError("identity")
        z = account(r)
        cost[a].append(z)
        times[f, a, n] = z["T"]
        values[f, a, n] = z
        position.append([f, a, n, j % 4, z["T"], z["entry"]])
        for i in x["tokens"]:
            persons[a][f"{b['seed']}/{i}/{n}"] = person(x, i)
    if len(times) != 64:
        raise ValueError("coverage")
    c = {f: {a: avg(times[f, a, j] for j in (0, 1)) for a in ARMS4} for f in N}
    C = {a: sum(v[a] for v in c.values()) for a in ARMS4}
    comp = {a: {k: sum(r[k] for r in cost[a]) * Q(1, 2) for k in cost[a][0]} for a in ARMS4}
    by = {}
    for f, v in c.items():
        a = route["two"][f]
        m = v[a]
        dev = [times[f, "H", n] - times[f, a, n] for n in [0, 1]]
        entry = avg(values[f, "H", n]["entry"] - values[f, a, n]["entry"] for n in [0, 1])
        by[f] = dict(
            v,
            choice=a,
            M=m,
            M3=v[route["three"][f]],
            IT_M=v["IT"] - m,
            H_M=v["H"] - m,
            pair=dev,
            entry_gap=entry,
        )
    M = sum(u["M"] for u in by.values())
    M3 = sum(u["M3"] for u in by.values())
    best = min(C["L"], C["IT"])
    enum = []
    for mask in product([0, 1], repeat=8):
        s = {a: sum(times[f, a, n] for f, n in zip(N, mask)) for a in ARMS4}
        enum.append(
            [s["IT"] - s["L"], s["IT"] - s["H"], s["L"] - s["H"], min(s["L"], s["IT"]) - s["H"]]
        )
    return dict(
        seed=b["seed"],
        den=b["den"],
        C=C,
        components=comp,
        per=by,
        M=M,
        M3=M3,
        G=best - C["H"],
        IT_M=C["IT"] - M,
        H_M=C["H"] - M,
        best_M=best - M,
        versus={k: C[k] - C["H"] for k in ARMS},
        predictions=diagnostics(c),
        people=persons,
        latency=summarize(persons),
        exchange=changes(persons),
        position=position,
        enum=enum,
    )


def windows(w):
    a, b, c, d, e, f = w
    wall = f - a
    thread = e - b if b is not None else None
    proc = d - c if c is not None else None
    return [
        wall,
        thread,
        proc,
        wall - thread if thread is not None else None,
        proc - thread if proc is not None and thread is not None else None,
    ]


def perturb(block, C, main):
    bank = {}
    for r in block["runs"]:
        f, n = r["body"]["flow"], r["body"]["rep"]
        bank[f, r["arm"], n] = {
            (j, k): (key, t, w)
            for (j, k, key, t), w in zip(jobs(r["body"]), r["forwards"], strict=True)
        }
    changes = []
    missing = []

    def impact(cost, a, bump):
        v = dict(cost)
        win = min(("L", "IT"), key=v.get)
        v[a] += bump
        return [v[win] - v["H"], min(v["L"], v["IT"]) - v["H"]]

    for (f, a, n), items in bank.items():
        for (j, k), (key, total, w) in items.items():
            name = [f, a, n, j, k, key]
            other = bank[f, a, 1 - n].get((j, k))
            if not other or key != other[0]:
                missing.append(name)
                continue
            effect = Q(other[1] - total, 2)
            changes.append(
                name
                + [
                    total,
                    other[1],
                    windows(w),
                    effect,
                    *impact(C, a, effect),
                    *impact(main, a, effect / 12),
                ]
            )
    return dict(missing=missing, changes=changes)


def analyze(blocks, route):
    if [b["seed"] for b in blocks] != list(range(21001, 21013)):
        raise ValueError("12 blocks")
    panelset = [panel(b, route) for b in blocks]
    seq = [p["C"] for p in panelset]
    all = gains(seq)
    per = {a: {} for a in ARMS4}
    group = defaultdict(list)
    perturbations = []
    for b, x in zip(blocks, panelset):
        for a in ARMS4:
            per[a].update(x["people"][a])
        for f, a, n, j, t, entry in x["position"]:
            group[f"{a}/{n}/{j}"].append(t)
        perturbations.append(perturb(b, x["C"], all["mean"]))
    return dict(
        primary=all,
        sessions=[gains(seq[:6]), gains(seq[6:])],
        leave_block=[gains(seq[:j] + seq[j + 1 :]) for j in range(12)],
        leave_flow={
            f: gains([{k: v - x["per"][f][k] for k, v in x["C"].items()} for x in panelset], 7)
            for f in N
        },
        blocks=panelset,
        overall=summarize(per),
        impact=perturbations,
        order={k: [len(t), avg(t)] for k, t in group.items()},
    )
