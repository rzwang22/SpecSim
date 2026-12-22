"""Historical CPU prices. No new measurements and no use of online targets."""

from collections import defaultdict
from functools import cache
from itertools import combinations, product
from pathlib import Path
from statistics import median
from experiments.E013.work import read, save
from experiments.E019.bench import work, load, prices
from experiments.E019.engine import ROOT as HISTORY

ROOT = Path("results/E020")
BLOCKS = (19001, 19002, 19003)
ARMS = ("A", "L", "IT")
KINDS = ("R0", "RB", "RS", "R+", "Rsep")
FIELDS = ("total", "build", "select")


def sample(v, kind):
    if kind == "Rsep":
        return sum(median(r[k] for r in v) for k in FIELDS)
    names = {"R0": FIELDS[:1], "RB": FIELDS[:2], "RS": ("total", "select"), "R+": FIELDS}[kind]
    return median(sum(r[k] for k in names) for r in v)


def tick(n, d):
    if type(n) != int or type(d) != int or min(n, d) < 1:
        raise ValueError("duration")
    return max(1, (n * 10000 + d) // (2 * d))


def tariff(bank, w, subset, kind, fixed=None):
    def samples(k):
        return [bank[k][j] for j in subset]

    den = fixed or median(sample(samples(k), "R0") for k in w["cal"])
    return den, {
        h: tick(sample(samples(h), kind if s == "D1" else "R0"), den)
        for h, (_, s, _) in w["keys"].items()
    }


def lines(w, forecast, price):
    jobs = defaultdict(list)
    for u in w["jobs"]:
        jobs[u["case"]].append(u)
    out = {g: {a: [] for a in ARMS} for g in "SN"}
    for group, t, cases, _ in forecast:
        if t:
            continue
        for case, _, x in cases:
            flow, arm, *_ = case.split("-")
            cum = orig = sw = d = v = 0
            end = {}
            for u in jobs[case]:
                j = u["step"] - 1
                changed = j and x["actions"][j] != x["actions"][j - 1]
                if u["stage"] == "D1" or x["actions"][j] == "A":
                    sw += int(changed)
                orig += u["pred"]
                cum += price[u["key"]] if price is not None else u["pred"]
                if u["stage"] == "D1":
                    d += 1
                else:
                    v += 1
                    end[orig] = [cum, sw]
            if orig != x["ticks"] or x["idle"] or sw != x["switches"]:
                raise ValueError("path")
            people = {i: [end[t] for t in p["delivery"]] for i, p in x["people"].items()}
            first = min(x[-1][0] for x in people.values())
            if first <= max(p["arrival"] for p in x["people"].values()):
                raise ValueError("need actual rerun")
            row = [cum, sw]
            for pos in (0, -1):
                row.extend(
                    [
                        sum(y[pos][0] - x["people"][i]["arrival"] for i, y in people.items()),
                        sum(y[pos][1] for y in people.values()),
                    ]
                )
            out[group][arm].append(row + [first, people, d, v])
    return out


def delta(all_lines, group, kind, b, t, col=0):
    v = all_lines[kind + str(b)][group]
    y = [i[col] - l[col] + (i[col + 1] - l[col + 1]) * t for i, l in zip(v["IT"], v["L"], strict=True)]
    return y + [sum(y)]


def ranges(data, g, k):
    result = []
    for t in range(2601):
        p = delta(data, g, "P", 0, t)

        def reversal(b):
            r = delta(data, g, k, b, t)
            return all(x * y > 0 for x, y in zip(r[:-1], p[:-1])) and r[-1] * p[-1] < 0

        if all(reversal(b) for b in BLOCKS):
            if result and result[-1][-1] + 1 == t:
                result[-1][-1] = t
            else:
                result.append([t, t])
    return result


@cache
def study():
    w = work()
    obj = load()
    base = prices(obj)
    raw = defaultdict(lambda: defaultdict(dict))
    for x in obj["records"]:
        raw[x["block"]][x["name"]][x["rep"]] = x["ns"]
    pred = read(HISTORY / "prediction.gz")
    coeff = {"P0": lines(w, pred, None)}
    table = {}
    noise = []
    for b in BLOCKS:
        for k in KINDS:
            den, price = tariff(raw[b], w, range(5), k)
            if k == "R0" and price != base[b]["ticks"]:
                raise ValueError("old price")
            table[k + str(b)] = price
            coeff[k + str(b)] = lines(w, pred, price)
        for subset, fixed in product(combinations(range(5), 3), (True, False)):
            den, price = tariff(raw[b], w, subset, "R+", base[b]["den"] if fixed else None)
            line = lines(w, pred, price)
            noise.append(
                dict(
                    b=b,
                    fixed=fixed,
                    subset=list(subset),
                    den=den,
                    earliest=min(y[6] for g in line.values() for a in g.values() for y in a),
                    **{g: [delta({"R+0": line}, g, "R+", 0, t)[-1] for t in (750, 800)] for g in "SN"},
                )
            )
    return dict(
        den=[base[b]["den"] for b in BLOCKS],
        prices=table,
        lines=coeff,
        noise=noise,
        ranges={g: {k: ranges(coeff, g, k) for k in KINDS} for g in "SN"},
    )


def summary(data):
    print("den", data["den"])
    for g in "SN":
        print(g, "ranges", data["ranges"][g])
        for k in ("P", *KINDS):
            print(
                g,
                k,
                [
                    [delta(data["lines"], g, k, b, t)[-1] for b in ((0,) if k == "P" else BLOCKS)]
                    for t in (0, 750, 800)
                ],
            )
        for fix in (True, False):
            print(
                g,
                "fixed",
                fix,
                [
                    [
                        sum(x[g][j] > 0 for x in data["noise"] if x["b"] == b and x["fixed"] == fix)
                        for b in BLOCKS
                    ]
                    for j in (0, 1)
                ],
            )
    print(
        "earliest",
        min(r[6] for m in data["lines"].values() for g in m.values() for a in g.values() for r in a),
        min(x["earliest"] for x in data["noise"]),
    )


if __name__ == "__main__":
    data = study()
    summary(data)
    save(ROOT / "bounds.gz", [data])
