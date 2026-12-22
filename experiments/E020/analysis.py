"""Frozen estimands. No re-fitting. Fractions are stored as strings, without rounding."""

from pathlib import Path
from fractions import Fraction as F
from statistics import median
from itertools import product
from experiments.E013.work import save, read
from .wall import parts, ARR
from .plan import N, ARMS, DATA
from .tabulate import table

TIER = ((7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000))


def missed(times, a, b):
    return [j + 1 for j, t in enumerate(times) if t > a + j * b]


def sign(n):
    return (n > 0) - (n < 0)


def index(r):
    return r.index(min(r))


def score(pred, observed, arms):
    if (
        not pred
        or len(pred) != len(observed)
        or any(len(r) != len(arms) or min(r) < 0 for r in [*pred, *observed])
    ):
        raise ValueError("domain")
    p, o = [list(map(sum, zip(*v))) for v in (pred, observed)]
    pick = index(p)
    best = min(o)
    uniform = o[pick] - best
    local = sum(y[index(x)] - min(y) for x, y in zip(pred, observed))
    delta = [y[-1] - y[-2] for y in observed]
    forecast = [x[-1] - x[-2] for x in pred]
    error = sum(forecast) - sum(delta)
    return dict(
        predicted=p,
        observed=o,
        pick=arms[pick],
        pred_optimal=[a for a, v in zip(arms, p) if v == min(p)],
        optimal=[a for a, v in zip(arms, o) if v == best],
        uniform=uniform,
        relative=F(uniform, best) if best else None,
        local=local,
        oracle=best - sum(map(min, observed)),
        delta=sum(delta),
        estimate=sum(forecast),
        error=error,
        abs_error=abs(error),
        hits=sum(sign(x) == sign(y) for x, y in zip(forecast, delta)),
        mae=F(sum(abs(x - y) for x, y in zip(forecast, delta)), len(pred)),
        flows=[
            dict(
                delta=y[-1] - y[-2],
                pick=arms[index(x)],
                opt=[a for a, v in zip(arms, y) if v == min(y)],
                loss=y[index(x)] - min(y),
            )
            for x, y in zip(pred, observed)
        ],
    )


def encode(obj):
    if isinstance(obj, F):
        return str(obj)
    if isinstance(obj, dict):
        return {k: encode(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [encode(v) for v in obj]
    return obj


def people(x):
    scale = F(5000, x["den"])
    origin = x["origin"]
    for j, c in enumerate("ABCD"):
        i = x["flow"] + c
        at = ARR[j]
        times = [(t - origin) * scale - at for t in x["delivery"][i]]
        wait = (x["admit"][i] - origin) * scale - at
        result = dict(
            arrival=at,
            wait=wait,
            ttft=times[0],
            response=times[-1],
            service=times[0] - wait,
            relative=times,
        )
        for kind, (a, b) in (("equal", (14000, 6000)), ("tiered", TIER[j])):
            misses = missed(times, a, b)
            result[kind] = dict(late=misses, first=misses[0] if misses else None)
        yield i, result


def compare(req, arm):
    pairs = {
        f"{i}.{r}": (req[arm, i, r], req["IT", i, r])
        for f, c, r in product(N, "ABCD", range(2))
        for i in [f + c]
    }
    out = {}
    for k in ("ttft", "response", "wait", "service"):
        delta = {i: y[k] - x[k] for i, (x, y) in pairs.items()}
        out[k] = dict(
            better=[i for i, v in delta.items() if v < 0],
            worse=[i for i, v in delta.items() if v > 0],
            max_harm=max([0, *delta.values()]),
            delta=delta,
        )
    for k in ("equal", "tiered"):
        out[k] = dict(
            rescue=[i for i, (x, y) in pairs.items() if x[k]["first"] and not y[k]["first"]],
            harm=[i for i, (x, y) in pairs.items() if y[k]["first"] and not x[k]["first"]],
        )
    out["early_late"] = [
        i for i, (x, y) in pairs.items() if x["ttft"] > y["ttft"] and x["response"] < y["response"]
    ]
    return out


def summary(req):
    s = dict(n=len(req), unique=len({i for i, r in req}))
    for metric in ("wait", "service", "ttft", "response"):
        v = sorted(p[metric] for p in req.values())
        s[metric] = [sum(v) / len(v), v[(95 * len(v) - 1) // 100]]
    for tag in ("equal", "tiered"):
        s[tag] = sum(not p[tag]["first"] for p in req.values())
    return s


def predictions():
    ds = {}
    for line in (DATA / "forecast.tsv").read_text().splitlines()[1:]:
        k, b, f, *vals = line.split()
        ds.setdefault(k + b, {})[f] = list(map(int, vals))
    return ds


def block(data):
    b, den = data["seed"], data["den"]
    costs = {}
    req = {}
    for x in data["runs"]:
        a, f, r = x["arm"], x["flow"], x["rep"]
        if (f, a, r) in costs or x["den"] != den:
            raise ValueError("sample")
        costs[f, a, r] = parts(x)
        for i, y in people(x):
            req[a, i, r] = y
    if len(costs) != 48 or len(req) != 192:
        raise ValueError("missing run")
    values = {
        f: {a: {k: F(costs[f, a, 0][k] + costs[f, a, 1][k], 2) for k in costs[f, a, 0]} for a in ARMS}
        for f in N
    }
    totals = {a: {k: sum(values[f][a][k] for f in N) for k in values[N[0]][a]} for a in ARMS}
    speed = F(den, 5000)
    results = {}
    for tag, forecast in predictions().items():
        for arms in (ARMS[1:], ARMS):
            for drop in ["all", *N]:
                keep = [f for f in N if f != drop]
                p = [[forecast[f][ARMS.index(a)] * speed for a in arms] for f in keep]
                t = [[values[f][a]["T"] for a in arms] for f in keep]
                results[f"{tag}/{len(arms)}/{drop}"] = score(p, t, arms)
    med = {
        k: median(results[k + str(i) + "/2/all"]["estimate"] for i in (19001, 19002, 19003))
        for k in ("R0", "R+")
    }
    return dict(
        block=b,
        den=den,
        totals=totals,
        components=values,
        deploy=results,
        history_median=med,
        contrast={a: compare(req, a) for a in ARMS[:2]},
        people=[[a, i, r, v] for (a, i, r), v in sorted(req.items())],
        latency={a: summary({(i, r): p for (arm, i, r), p in req.items() if arm == a}) for a in ARMS},
    )


def report(snapshot, out):
    blocks = [block(read(snapshot / f"{b}.gz")[0]) for b in range(20001, 20004)]
    save(out / "analysis.gz", map(encode, blocks))

    def rows():
        for v in blocks:
            for key, s in v["deploy"].items():
                tag, n, f = key.split("/")
                yield [
                    v["block"],
                    tag,
                    n,
                    f,
                    s["pick"],
                    ",".join(s["optimal"]),
                    *s["observed"][-2:],
                    s["observed"][0] if n == "3" else "-",
                    s["delta"],
                    s["delta"] * 5000 / v["den"],
                    s["uniform"],
                    s["relative"] if s["relative"] is not None else "-",
                    *[s[k] for k in ("local", "oracle", "hits", "mae", "error", "abs_error")],
                ]

    table(
        out / "deployment.tsv",
        "block forecast arms kept_except pick optimal L_ns IT_ns A_ns delta_ns delta_ticks uniform_ns relative local_ns oracle_ns hits mae_ns error_ns abs_error_ns",
        rows(),
    )
    all_people = {
        a: summary(
            {(i, (v["block"], r)): p for v in blocks for arm, i, r, p in v["people"] if arm == a}
        )
        for a in ARMS
    }
    save(out / "overall.gz", [encode(all_people)])
    return blocks
