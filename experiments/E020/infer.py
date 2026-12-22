"""Recompute all estimands as rational numbers. The CPU denominator belongs to the new block."""

from fractions import Fraction as Q
from collections import defaultdict
from itertools import product
from .actual import snapshot, rows, same, N, A
from .oracle import tsv
from experiments.E019.reference import TIERS


def wire(x):
    if isinstance(x, dict):
        return {k: wire(v) for k, v in x.items()}
    if isinstance(x, (tuple, list)):
        return [wire(v) for v in x]
    return str(x) if isinstance(x, Q) else x


def minima(a):
    return [i for i in range(len(a)) if a[i] == min(a)]


def diff(r):
    return r[-1] - r[-2]


def losses(pred, real, arms):
    estimate = [sum(col) for col in zip(*pred)]
    actual = [sum(col) for col in zip(*real)]
    pi = minima(estimate)
    oi = minima(actual)
    fee = actual[pi[0]] - actual[oi[0]]
    people = []
    hits = 0
    for p, r in zip(pred, real, strict=True):
        j = minima(p)[0]
        people.append(
            dict(delta=diff(r), pick=arms[j], opt=[arms[k] for k in minima(r)], loss=r[j] - min(r))
        )
        hits += int(diff(p) * diff(r) > 0 or diff(p) == diff(r) == 0)
    err = diff(estimate) - diff(actual)
    return dict(
        pick=arms[pi[0]],
        predicted=estimate,
        pred_optimal=[arms[j] for j in pi],
        optimal=[arms[j] for j in oi],
        observed=actual,
        uniform=fee,
        local=sum(x["loss"] for x in people),
        oracle=min(actual) - sum(min(x) for x in real),
        relative=Q(fee, min(actual)) if min(actual) else None,
        hits=hits,
        estimate=diff(estimate),
        error=err,
        delta=diff(actual),
        abs_error=abs(err),
        mae=Q(sum(abs(diff(p) - diff(r)) for p, r in zip(pred, real)), len(real)),
        flows=people,
    )


def observe(x, i):
    den = x["den"]
    j = ord(i[-1]) - 65
    start = [0, 0, 6000, 11000][j]
    offset = 5000 * x["origin"] + start * den
    times = [t * 5000 - offset for t in x["delivery"][i]]
    a = x["admit"][i] * 5000 - offset
    z = dict(
        arrival=start,
        wait=Q(a, den),
        relative=[Q(t, den) for t in times],
        service=Q(times[0] - a, den),
        ttft=Q(times[0], den),
        response=Q(times[-1], den),
    )
    for tag, (first, period) in [("equal", (14000, 6000)), ("tiered", TIERS[j])]:
        late = [k + 1 for k, t in enumerate(times) if t > den * (first + period * k)]
        z[tag] = dict(late=late, first=min(late, default=None))
    return z


def metrics(values):
    n = len(values)
    stats = dict(n=n, unique=32)
    for name in ("response", "ttft", "wait", "service"):
        arr = sorted(p[name] for p in values)
        stats[name] = [sum(arr) / n, arr[n - 1 - n // 20]]
    for name in ("equal", "tiered"):
        stats[name] = sum(p[name]["late"] == [] for p in values)
    return stats


def compare(h, other):
    items = {i + "." + str(r): (h[other, i, r], h["IT", i, r]) for a, i, r in sorted(h) if a == "IT"}
    res = {}
    for field in ("response", "ttft", "wait", "service"):
        plus = []
        minus = []
        diffs = {}
        for i, (a, b) in items.items():
            v = diffs[i] = b[field] - a[field]
            if v > 0:
                plus.append(i)
            if v < 0:
                minus.append(i)
        res[field] = dict(better=minus, worse=plus, max_harm=max(0, max(diffs.values())), delta=diffs)
    res["early_late"] = [
        i for i in items if i in res["ttft"]["better"] and i in res["response"]["worse"]
    ]
    for field in ("equal", "tiered"):
        good = {i for i, (a, b) in items.items() if not a[field]["late"]}
        now = {i for i, (a, b) in items.items() if not b[field]["late"]}
        res[field] = dict(rescue=sorted(now - good), harm=sorted(good - now))
    return res


def audit(src, cpu, formal=True):
    cases = dict(rows(src / "cases.gz"))
    plans = ["P0", *[s + str(b) for s in ("R0", "R+") for b in range(19001, 19004)]]
    output = []
    table = []
    allp = defaultdict(list)
    raw = []
    for z, records in snapshot(cpu, formal):
        seed, den = z["seed"], z["den"]
        raw.append((z, records))
        h = {}
        means = {f: {a: defaultdict(Q) for a in A} for f in N}
        total = {a: defaultdict(Q) for a in A}
        for x, r in zip(z["runs"], records, strict=True):
            f, a = x["flow"], x["arm"]
            for k, u in r["cost"].items():
                means[f][a][k] += Q(u, 2)
                total[a][k] += Q(u, 2)
            for i in x["tokens"]:
                person = h[a, i, x["rep"]] = observe(x, i)
                allp[a].append(person)
        deployment = {}
        for tag, n, ex in product(plans, [2, 3], ["all", *N]):
            arms = A[-n:]
            Fs = [f for f in N if f != ex]
            rate = tag[:-5] + "-" + tag[-5:] if tag != "P0" else "P-0"
            expected = [[Q(cases[f"{f}-{a}-{rate}-0"]["ticks"] * den, 5000) for a in arms] for f in Fs]
            observed = [[means[f][a]["T"] for a in arms] for f in Fs]
            item = deployment[f"{tag}/{n}/{ex}"] = losses(expected, observed, arms)
            t = item["observed"]
            table.append(
                [
                    seed,
                    tag,
                    n,
                    ex,
                    item["pick"],
                    ",".join(item["optimal"]),
                    t[-2],
                    t[-1],
                    t[0] if n == 3 else "-",
                    diff(t),
                    diff(t) * 5000 / den,
                    item["uniform"],
                    "-" if min(t) == 0 else item["relative"],
                    item["local"],
                    item["oracle"],
                    item["hits"],
                    item["mae"],
                    item["error"],
                    item["abs_error"],
                ]
            )
        hist = {
            k: sorted(deployment[f"{k}{b}/2/all"]["estimate"] for b in range(19001, 19004))[1]
            for k in ["R0", "R+"]
        }
        output.append(
            dict(
                block=seed,
                den=den,
                totals=total,
                components=means,
                people=[[*k, h[k]] for k in sorted(h)],
                latency={a: metrics([h[k] for k in h if k[0] == a]) for a in A},
                history_median=hist,
                contrast={a: compare(h, a) for a in A[:2]},
                deploy=deployment,
            )
        )
    same(rows(src / "analysis.gz"), wire(output), "analysis")
    same(rows(src / "overall.gz"), [wire({a: metrics(v) for a, v in allp.items()})], "pooled")
    tsv(
        (src / "deployment.tsv").read_text().splitlines(),
        "block forecast arms kept_except pick optimal L_ns IT_ns A_ns delta_ns delta_ticks uniform_ns relative local_ns oracle_ns hits mae_ns error_ns abs_error_ns",
        table,
    )
    return raw, output
