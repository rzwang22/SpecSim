"""Independent raw timing -> tariffs, affine coefficients and strict integer intervals."""

from itertools import combinations, product
from collections import defaultdict
from fractions import Fraction
from functools import cache
from experiments.E019.cpu import validate, DATA, rows, same, check
from experiments.E019.snapshot import expand
from experiments.E019.reference import S, N, A

BLOCKS = (19001, 19002, 19003)
KINDS = ("R0", "RB", "RS", "R+", "Rsep")


def inputs():
    w = rows(DATA / "work.gz")[0]
    x = expand(DATA / "cpu.gz")
    bank = {b: defaultdict(list) for b in BLOCKS}
    for r in x["records"]:
        bank[r["block"]][r["name"]].append(r)
    return w, bank


def middle(seq):
    v = sorted(seq)
    return v[len(v) // 2]


def price(w, v, tag, indices, den=None):
    den = den or middle(middle(v[k][i]["ns"]["total"] for i in indices) for k in w["cal"])
    out = {}
    for k, (_, stage, _) in w["keys"].items():
        samples = [v[k][i]["ns"] for i in indices]

        def calc(z):
            return (
                z["total"]
                + z.get("build", 0) * (tag in ("RB", "R+"))
                + z.get("select", 0) * (tag in ("RS", "R+"))
            )

        value = middle(map(calc, samples))
        if tag == "Rsep" and stage == "D1":
            value += sum(middle(z[t] for z in samples) for t in ["build", "select"])
        out[k] = max(1, int(Fraction(5000 * value, den) + Fraction(1, 2)))
    return den, out


def rates(w, bank, got):
    want = {}
    for b in BLOCKS:
        for k, items in bank[b].items():
            same(
                [(v["name"], v["block"], v["rep"]) for v in items],
                [(k, b, j) for j in range(5)],
                "binding",
            )
        for tag in KINDS:
            _, want[tag + str(b)] = price(w, bank[b], tag, range(5))
    same(got, want, "tariffs")
    return want


def derive(w, p, fee):
    jobs = defaultdict(list)
    for job in w["jobs"]:
        jobs[job["case"]].append(job)
    result = {}
    for group, t, cases, _ in p:
        if t:
            continue
        result[group] = arms = {a: [] for a in A}
        for name, _, x in cases:
            a = name.split("-")[1]
            n = switches = 0
            old = new = 0
            pos = {}
            for u in jobs[name]:
                old += u["pred"]
                new += fee[u["key"]] if fee else u["pred"]
                if u["stage"] == "V":
                    n += 1
                    switches += int(n > 1 and x["actions"][n - 1] != x["actions"][n - 2])
                    pos[old] = [new, switches]
            people = {i: [pos[t] for t in h["delivery"]] for i, h in x["people"].items()}
            v = [new, switches]
            for j in [0, -1]:
                v.extend(
                    [
                        sum(q[j][0] - x["people"][i]["arrival"] for i, q in people.items()),
                        sum(q[j][1] for q in people.values()),
                    ]
                )
            earliest = min(q[-1][0] for q in people.values())
            check(earliest > 11000 and x["idle"] == 0 and old == x["ticks"], "continuous occupancy")
            arms[a].append(v + [earliest, people, len(jobs[name]) - n, n])
    return result


def diff(d, t):
    return [(i[0] - l[0]) + t * (i[1] - l[1]) for i, l in zip(d["IT"], d["L"], strict=True)]


def audit(data):
    w, bank = inputs()
    p = rows(DATA / "prediction.gz")
    old, _, _ = validate(w, p, expand(DATA / "cpu.gz"))
    den = [old[b]["den"] for b in BLOCKS]
    prices = rates(w, bank, data["prices"])
    lines = {k: derive(w, p, v) for k, v in dict(prices, P0=None).items()}
    ranges = {}
    for g, k in product("SN", KINDS):
        ok = []
        for t in range(2601):
            base = diff(lines["P0"][g], t)

            def good(q):
                return sum(q) * sum(base) < 0 and min(u * v for u, v in zip(q, base)) > 0

            if all(good(diff(lines[k + str(b)][g], t)) for b in BLOCKS):
                ok.append(t)
        runs = [
            [i, j]
            for i, j in zip(
                [x for x in ok if x - 1 not in ok], [x for x in ok if x + 1 not in ok], strict=True
            )
        ]
        ranges.setdefault(g, {})[k] = runs
    noise = []
    for b, idx, fixed in product(BLOCKS, combinations(range(5), 3), [True, False]):
        d, v = price(w, bank[b], "R+", idx, old[b]["den"] if fixed else None)
        part = derive(w, p, v)
        earliest = min(r[6] for z in part.values() for l in z.values() for r in l)
        noise.append(
            dict(
                b=b,
                fixed=fixed,
                subset=list(idx),
                den=d,
                earliest=earliest,
                **{g: [sum(diff(part[g], t)) for t in [750, 800]] for g in "SN"},
            )
        )
    same(data, dict(prices=prices, lines=lines, ranges=ranges, noise=noise, den=den), "rates")
    return prices
