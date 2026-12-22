"""Exact finite-population contrasts. Historical controls never enter allocation."""

from fractions import Fraction as Q
from itertools import combinations, product
from functools import cache
from pathlib import Path
from experiments.E021.mapping import freeze
from experiments.E021.past import wire
from experiments.E013.work import dump, save
from .format import N, ROOT, read, one, require
from .entry import simulate, Table


def mean(xs):
    a = list(xs)
    return Q(sum(a), len(a))


def mechanism(s, d, k, full):
    return dict(
        J=s + d,
        J_same=s,
        J_diff=d,
        K=k,
        D=full,
        J_K=s + d - k,
        K_D=k - full,
        support=s + d > 0 and d > abs(s) and k > 0 and full > 0,
    )


def fixed(seq):
    l, i, h = map(mean, zip(*seq, strict=True))
    return min(l, i) - h, mean(min(a, b) - c for a, b, c in seq)


def enumerate_sets(c, chosen):
    group = frozenset(chosen)
    require(len(chosen) == len(group) == 3 and group <= set(N) and set(c) == set(N), "population")
    require(
        all(
            set(v) == {"IT", "L"} and all(type(q) in (int, Q) and q >= 0 for q in v.values())
            for v in c.values()
        ),
        "cost",
    )
    price = lambda t: sum(c[f]["L" if f in t else "IT"] for f in N)
    h, l, i = map(price, [group, N, ()])
    vals = [[list(t), price(t), price(t) - h, len(set(t) - group)] for t in combinations(N, 3)]
    m = mean(r[1] for r in vals)
    require(m == Q(3 * l + 5 * i, 8), "three of eight")
    low = min(r[1] for r in vals)
    strata = []
    for k in range(4):
        gaps = [d for _, _, d, a in vals if k == a]
        strata.append(dict(k=k, size=len(gaps), mean=mean(gaps), lo=min(gaps), hi=max(gaps)))
    return dict(
        I=i,
        L=l,
        H=h,
        mean=m,
        delta=m - h,
        relative=Q(m - h, m) if m else None,
        fixed=min(l, i) - h,
        sets=vals,
        best=[t for t, v, _, _ in vals if v == low],
        rank=1 + sum(d < 0 for _, _, d, _ in vals),
        strata=strata,
        any_min=min(price([f for f, on in zip(N, bits) if on]) for bits in product([0, 1], repeat=8)),
    )


def selected():
    return [f for f, k in freeze()["two"].items() if k == "L"]


def tally(raw):
    events = [e for e in raw["events"] if e["event"] == "start"]
    by = [[r for r in events if r["stage"] == k] for k in ("D1", "V")]
    count = list(map(len, by))
    price = [sum(e["duration_us"] for e in row) for row in by]
    return [*count, *price, sum(price)]


@cache
def predict():
    data = {}
    prices = {}
    route = freeze()
    group = selected()
    for f in N:
        q = data[f] = {}
        for rule in ("IT", "L"):
            _, r, x = simulate(f, f, f + "-anchor-" + rule, Table(dict.fromkeys(N, rule)))
            q[rule] = tally(r)
            require(q[rule][-1] == x["ticks"] == route["predictions"][f][rule], f)
            q[rule + "_shape"] = [
                [e["step"], e["stage"], e.get("execution", e.get("quote")), e["physical_key"]]
                for e in r["events"]
                if e["event"] == "start"
            ]
        q["change"] = [a - b for a, b in zip(q["L"], q["IT"])]
        prices[f] = {k: q[k][-1] for k in ("L", "IT")}
    totals = {}
    for j in range(5):
        v = enumerate_sets({f: {k: q[k][j] for k in ("L", "IT")} for f, q in data.items()}, group)
        for k in ("I", "L", "H", "mean"):
            totals.setdefault(k, []).append(v[k])
    plain = [f for f, r in data.items() if r["change"][1] < 0]
    simplified = [f for f, r in data.items() if 1994 * r["change"][0] + 5000 * r["change"][1] < 0]
    return dict(
        by_flow=data,
        totals=totals,
        distribution=enumerate_sets(prices, group),
        P=group,
        v_only=plain,
        fixed_fee=simplified,
        official_calls=112 * sum(t[0] + t[1] for t in totals.values()),
    )


@cache
def past():
    group = selected()

    def panel(files, old=False):
        c = {f: {a: [] for a in ("IT", "L")} for f in N}
        for file in files:
            for r in one(file)["runs"]:
                a = r["arm"]
                if a not in ("IT", "L"):
                    continue
                x = r if old else r["body"]
                c[x["flow"]][a].append(
                    x["end"] - x["origin"] if old else r["window"][-1] - r["window"][0]
                )
        require(
            all(len(v) == len(files) * 2 for q in c.values() for v in q.values()), "historical coverage"
        )
        costs = {f: {a: mean(v) for a, v in q.items()} for f, q in c.items()}
        return dict(enumerate_sets(costs, group), per=costs)

    old = sorted(Path("results/E020/cpu").glob("2*.gz"))
    new = sorted(Path("results/E021/cpu").glob("s*/21*.gz"))
    require(len(old) == 3 and len(new) == 12, "history")
    return panel(old, True), panel(new[:6]), panel(new[6:]), panel(new)


def write(folder):
    p = predict()
    save(folder / "forecast.gz", [wire(p)])
    save(folder / "history.gz", map(wire, past()))
    with (folder / "prices.tsv").open("x") as dst:
        print("flow", "rule", "D1", "V", "D_ticks", "V_ticks", "ticks", sep="\t", file=dst)
        for f, q in p["by_flow"].items():
            for k in ["IT", "L", "change"]:
                print(f, k, *q[k], sep="\t", file=dst)
    print("predicted", p["totals"], p["official_calls"], p["P"], p["v_only"], p["fixed_fee"])
    for panel in past():
        print(panel["rank"], panel["delta"], panel["best"], panel["any_min"])


if __name__ == "__main__":
    write(ROOT)
