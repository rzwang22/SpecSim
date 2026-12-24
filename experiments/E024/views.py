"""Small deterministic views of already verified rows. Reconstruct large detail locally."""

from collections import Counter, defaultdict
from fractions import Fraction as F
from pathlib import Path
from experiments.E023.integrity import decode, exact, wire, check, one, same
from experiments.E023.audit import text
from .protocol import ROOT
from .analysis import mean


def table(path, head, records):
    with path.open("x") as fp:
        print(*head.split(), file=fp, sep="\t")
        for row in records:
            check(len(row) == len(head.split()), path.name)
            print(
                *[
                    wire(text(v)).decode()
                    if isinstance(v, (dict, list, tuple))
                    else v
                    if v is not None
                    else ""
                    for v in row
                ],
                file=fp,
                sep="\t",
            )


def render(path):
    tr = decode((ROOT / "training.json").read_bytes())
    x = decode((path / "summary.json").read_bytes())
    perf = x["performance"]
    arms = "ILHCTQ"
    prices = {}
    stages = defaultdict(Counter)
    act = defaultdict(dict)
    for s, b, attempt, j, f, a, m, mode, den, h, dt, c in exact(path / "prices.gz", 6624, list):
        prices[s, f, a, m] = dt
        act[f, a][s] = mode
        for tag in ("D1", "V", "entry", "select", "residual", "build", "forward"):
            stages[f, a][tag] += c[tag]
    slow = {}
    jobs = defaultdict(Counter)
    reps = defaultdict(list)
    for t in exact(path / "work.gz", typ=list):
        s, b, f, a, m, idx, k, key, bs, width, band, fee, total, forward, read, wins, twin = t
        jobs[f, a][k] += 1
        if k not in slow or slow[k][12] < total:
            slow[k] = t
        reps[s, b, f, a, m].append([idx, k, key, total])
    per_flow = []
    for f, v in sorted(tr["rows"].items()):
        for a in arms:
            paid = mean(prices[s, f, a, n] for s in range(1, 7) for n in (0, 1))
            comp = {k: F(n, 12) for k, n in stages[f, a].items()}
            per_flow.append(
                [
                    f,
                    v["group"],
                    v["p"],
                    a,
                    [act[f, a][s] for s in range(1, 7)],
                    paid,
                    jobs[f, a]["D1"],
                    jobs[f, a]["V"],
                    comp,
                ]
            )
    table(path / "flows.tsv", "flow group p arm actions mean_ns D1_n V_n mean_parts_ns", per_flow)
    parts = []
    for a in "ILHCQ":
        for label, row in sorted(perf["breakdown"][a].items()):
            parts.append(
                [
                    a,
                    label,
                    *[
                        row[k]
                        for k in "total same diff combo resX resT same_n diff_n X_IT T_IT".split()
                    ],
                ]
            )
    table(
        path / "pairs.tsv",
        "arm slice ns same diff combo residual_X residual_T matches disagreements X_IT_only T_IT_only",
        parts,
    )
    tables = []
    view = []
    for a in "ILHCQ":
        for field in ("ttft", "response", "wait"):
            for level in ("occurrence", "person", "source"):
                stats = x["harm"][a][level][field]
                tables.append(
                    [
                        a,
                        level,
                        field,
                        *[stats[k] for k in "n mean p95 maximum better worse tied worst".split()],
                    ]
                )
        for d in ["equal", "tiered"]:
            st = x["harm"][a][d]
            view.append(
                [
                    a,
                    d,
                    *[
                        st[k]
                        for k in "n new rescued both_met both_late late_T late_X net_tokens".split()
                    ],
                ]
            )
    table(
        path / "harm.tsv",
        "against unit metric n mean_tick p95_tick max_tick better worse tied worst",
        tables,
    )
    table(
        path / "deadlines.tsv",
        "against scheme n new rescued both_met both_late T_late_tokens X_late_tokens net",
        view,
    )
    ids = {}
    frequency = Counter()
    losses = defaultdict(list)
    for a in "ILHCQ":
        for metric in ("wait", "ttft", "response"):
            uid = x["harm"][a]["occurrence"][metric]["worst"]
            losses[tuple(uid)].append((a, metric))
    switches = Counter()
    srcgroups = defaultdict(set)
    for uid, data in exact(path / "requests.gz", 4416, list):
        s, b, f, m, i, k = uid
        frequency[k] += 1
        srcgroups[k].add(i)
        if tuple(uid) in losses:
            ids[str(uid)] = dict(
                uid=uid,
                extreme=losses[tuple(uid)],
                timing=data,
                work={a: reps[s, b, f, a, m] for a in arms},
            )
        for scheme in ("equal", "tiered"):
            first, step = (
                (14000, 6000)
                if scheme == "equal"
                else dict(A=(7000, 4000), B=(15000, 9000), C=(12000, 5000), D=(22000, 8000))[i[-1]]
            )

            def violations(a):
                return {j + 1 for j, t in enumerate(data[a][1]["delivery"]) if F(t) > first + j * step}

            target = violations("T")
            for a in "ILHCQ":
                other = violations(a)
                assert (
                    len(other) == data[a][1][scheme]["late"]
                    and len(target) == data["T"][1][scheme]["late"]
                )
                switches[a, scheme, "new"] += len(target - other)
                switches[a, scheme, "rescued"] += len(other - target)
                switches[a, scheme, "tied_exchange"] += int(
                    len(target) == len(other) and target != other
                )
    table(
        path / "exchange.tsv",
        "against scheme new_token rescued_token tied_count_exchange",
        [
            [a, d, *[switches[a, d, k] for k in ("new", "rescued", "tied_exchange")]]
            for a in "ILHCQ"
            for d in ("equal", "tiered")
        ],
    )
    table(
        path / "sources.tsv",
        "source occurrences distinct_requests",
        [
            [key, frequency[key], len(srcgroups[key])]
            for j in range(1, 9)
            for c in "ABCD"
            for key in [f"N0{j}{c}"]
        ],
    )
    (path / "extremes.json").write_bytes(wire(dict(slowest=slow, requests=ids)) + b"\n")
    records = []
    for label, r in [("main", perf["main"])] + [
        (tag + str(i + 1), r) for tag in ("single", "half", "omit") for i, r in enumerate(perf[tag])
    ]:
        records.append([label, *r["W"], r["G"], r["fixed"], r["relative"], r["within"], r["bias"]])
    table(path / "sessions.tsv", "scope I L H C T Q G fixed relative within bias", records)
