"""Independent CPU reconstruction, invoked without site packages. Output is never an input."""

from collections import Counter, defaultdict
from fractions import Fraction as R
from itertools import zip_longest
from pathlib import Path
import sys
from experiments.E014.reference import estimate, band
from experiments.E023.audit import expected, text, timing, windows
from experiments.E023.reference import sources
from experiments.E023.integrity import same, digest, one, sha, check, wire, exact
from . import protocol, oracle, stats_ref, individual, schedule_ref
from .strict import compare_rows


def score(data, groups, work, counts):
    v = stats_ref.study(data, groups)
    g = v["main"]["G"]
    matched = 0
    low = None
    signed = []
    ties = flips = nonpos = 0
    for row in work:
        mirror = row[16]
        if mirror is None:
            continue
        matched += 1
        cost = mirror - row[12]
        u = stats_ref.swap(v["main"]["W"], row[3], cost)
        if low is None or low[0] > u:
            low = [u, row[:8], cost]
        change = u < 0 < g or g < 0 < u
        if change or u == 0:
            signed.append([row[:8], cost, u])
        flips += change
        ties += not u
        nonpos += u <= 0
    v["replace"] = dict(
        matched=matched,
        missing=len(work) - matched,
        flip=flips,
        zero=ties,
        nonpositive=nonpos,
        minimum=low,
        events=signed,
    )
    v["decision"] = stats_ref.gate(v, counts, v["replace"])
    return text(v)


def confirm(view, *inputs):
    same(view, score(*inputs), "reference estimands")


def compute(folder, formal):
    source, raw = protocol.bind(folder, formal)
    plans = schedule_ref.build()
    same(plans, list(exact(protocol.ROOT / "schedule.gz", 6)), "precommitted permutation")
    grid = estimate(0)
    aggregate = defaultdict(Counter)
    absent = set()
    prices = []
    steps = []
    mismatches = []
    requests = []
    blocks = []
    ignored = 0
    values = defaultdict(dict)
    specs = [p for s in plans for p in s["blocks"]]
    for p, (z, obs) in zip(specs, oracle.sessions(folder, plans, sha(protocol.FILE)), strict=True):
        s = z["session"]
        b = z["seed"]
        blocks.append([s, b, z["attempt"], z["den"]])
        bank = {tuple(k): (r, v) for k, r, v in zip(p["order"], z["runs"], obs, strict=True)}
        for idx, (f, a, m) in enumerate(p["order"]):
            r, v = bank[f, a, m]
            role = p["tables"][a][f]
            outer = windows(r["window"])
            values[s, f, m][a] = (role, outer[0])
            comp = dict(
                v["cost"],
                thread=outer[1],
                process=outer[2],
                forward=sum(t[5] - t[0] for t in r["forwards"]),
            )
            for k, n in comp.items():
                if n is None:
                    absent.add((a, k))
                    aggregate[a][k] += 0
                else:
                    aggregate[a][k] += n
            prices.append(
                [
                    s,
                    b,
                    z["attempt"],
                    idx,
                    f,
                    a,
                    m,
                    role,
                    z["den"],
                    digest(p["tables"][a]),
                    outer[0],
                    comp,
                ]
            )
            ignored += v["unvisited"]
            discrepancies = v["bad"][:]
            keys, actions, _ = expected(f, role)
            for tag, actual, gold in (("key", v["keys"], keys), ("selection", v["actions"], actions)):
                for pos, (found, want) in enumerate(zip_longest(actual, gold), 1):
                    if found != want:
                        discrepancies.append([tag, pos, None, found, want])
            mismatches.extend([s, b, f, a, m, *x] for x in discrepancies)
            twin, peer = bank[f, a, 1 - m]
            for j, (round_id, stage, key) in enumerate(v["keys"]):
                slot = {"D1": "d", "V": "v"}[stage]
                o = r["body"]["rounds"][round_id - 1]
                ns = o[slot]["ns"]
                width = ns["head"] // len(o["out"])
                m0 = len(o["out"])
                bucket = band(width)
                charge = 1994 if stage == "D1" else grid[(m0 - 1) * 4 + bucket][0]
                tie = round_id - int(stage == "D1")
                same_prefix = (
                    peer["keys"][: j + 1] == v["keys"][: j + 1]
                    and peer["actions"][:tie] == v["actions"][:tie]
                )
                other = (
                    twin["body"]["rounds"][round_id - 1][slot]["ns"]["total"] if same_prefix else None
                )
                timer = windows(r["forwards"][j])
                steps.append(
                    [
                        s,
                        b,
                        f,
                        a,
                        m,
                        round_id,
                        stage,
                        key,
                        m0,
                        width,
                        bucket,
                        charge,
                        ns["total"],
                        timer[0],
                        ns["read"],
                        timer,
                        other,
                    ]
                )
            if a == "T":
                for who, src in sorted(sources(f).items()):
                    rows = {}
                    for arm, table in p["tables"].items():
                        body = bank[f, arm, m][0]["body"]
                        rows[arm] = [table[f], timing(body, who)]
                    requests.append([[s, b, f, m, who, src], rows])
    check(len(prices) == 6624 and len(requests) == 4416, "inventory")
    counts = Counter({k: 0 for k in ["id", "ppm", "q", "selection", "key", "visited", "output"]})
    counts.update(x[5] for x in mismatches)
    groups = {k: d["group"] for k, d in schedule_ref.train()["rows"].items()}
    perf = score(values, groups, steps, counts)
    valid = perf["decision"]["valid"]
    parts = {
        a: {k: None if (a, k) in absent else str(R(total, 12)) for k, total in row.items()}
        for a, row in aggregate.items()
    }
    ans = dict(
        status="complete" if valid else "incomparable",
        source=source,
        raw=digest(raw),
        blocks=blocks,
        primary=perf["main"]["G"] if valid else None,
        performance=perf,
        unvisited=ignored,
        errors=counts,
        calls=Counter(q[6] for q in steps),
        timing=parts,
        harm=text(individual.summary(requests)),
    )
    return ans, dict(prices=prices, work=steps, requests=requests, differences=mismatches)


def audit(folder, out, formal=False):
    ans, tables = compute(folder, formal)
    for name, lines in tables.items():
        compare_rows(out / (name + ".gz"), lines)
    check((out / "summary.json").read_bytes() == wire(ans) + b"\n", "full summary")
    check(
        {p.name for p in out.iterdir()} == {"summary.json", *(name + ".gz" for name in tables)}, "views"
    )
    print(
        "independent",
        ans["status"],
        ans["source"],
        ans["primary"],
        dict(ans["calls"]),
        dict(ans["errors"]),
        flush=True,
    )


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]), "--formal" in sys.argv)
