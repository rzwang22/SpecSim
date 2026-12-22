"""Gate the primary claim; keep arithmetic in integer nanoseconds or rational form."""

from fractions import Fraction as Q
from experiments.E013.work import dump, save
from .reader import durations, content
from .metrics import gains, analyze, avg, sign
from .mapping import ARMS
from .schedule import ARMS4
from .past import wire

TARGET = "edd8d1dd1fb18bc3813a13f7472bf647b170d4736475a2323221431d3867baea"


def verdict(costs, status):
    if len(costs) != 12:
        return dict(state="incomplete")
    if status != "comparable":
        return dict(state=status)
    d = gains(costs)
    s = sign(d["G"])
    g = [min(c["L"], c["IT"]) - c["H"] for c in costs]
    if d["oracle_gap"] < 0 or d["G"] != avg(g) + d["oracle_gap"]:
        raise ValueError("oracle")
    gs = [gains(v)["G"] for v in (costs[:6], costs[6:])]
    return dict(
        state="complete",
        sign=s,
        sessions_agree=bool(s) and all(sign(x) == s for x in gs),
        blocks_agree=bool(s) and all(sign(x) == s for x in g),
        signs=[sum(sign(x) == j for x in g) for j in (1, 0, -1)],
        worst=min(g),
        best=max(g),
    )


def influence(cost, arm, total, twin, den=1):
    fixed = min(("L", "IT"), key=cost.get)
    alt = cost.copy()
    alt[arm] += Q(twin - total, 2 * den)
    return alt[fixed] - alt["H"], min(alt["L"], alt["IT"]) - alt["H"]


def rows(blocks, analysis):
    primary = analysis["primary"]
    for b, p, trial in zip(blocks, analysis["blocks"], analysis["impact"], strict=True):
        changes = trial["changes"]
        for x in changes:
            _, arm, _, _, _, _, v, twin, _, _, *g = x
            if g != [*influence(p["C"], arm, v, twin), *influence(primary["mean"], arm, v, twin, 12)]:
                raise ValueError("directed")
        # Include target windows even if a mirrored physical key is absent.
        target = []
        for r in b["runs"]:
            for k, w in zip(r["keys"], r["forwards"], strict=True):
                j, stage, key = k
                if key == TARGET:
                    raw = r["body"]["rounds"][j - 1]["v"]
                    target.append(
                        [
                            r["body"]["flow"],
                            r["arm"],
                            r["body"]["rep"],
                            j,
                            stage,
                            raw["ns"]["total"],
                            durations(w),
                        ]
                    )
        options = []
        for col in zip(*p["enum"]):
            options.append([min(col), max(col), *[sum(sign(x) == j for x in col) for j in (1, 0, -1)]])
        seed = p["seed"]
        gap = p["G"]
        if p["IT_M"] - p["H_M"] != p["versus"]["IT"] or p["best_M"] - p["H_M"] != gap:
            raise ValueError("decomposition")
        yield dict(
            seed=seed,
            den=b["den"],
            C=p["C"],
            G=gap,
            versus=p["versus"],
            M=p["M"],
            M3=p["M3"],
            IT_M=p["IT_M"],
            H_M=p["H_M"],
            best_M=p["best_M"],
            ranges=options,
            target=target,
            changes=len(changes),
            missing=len(trial["missing"]),
            flips=[
                sum(sign(x[10 + j]) != sign(ref) for x in changes)
                for j, ref in enumerate([gap, gap, primary["G"], primary["G"]])
            ],
            largest=max(changes, key=lambda x: abs(x[9]), default=None),
            slowest=max(changes, key=lambda x: x[6], default=None),
        )


def report(folder, out, formal=False):
    from .post import diagnose

    route, blocks, data = content(folder, formal)
    status = diagnose(data)
    result = analyze(blocks, route)
    head = verdict([x["C"] for x in result["blocks"]], status["status"])
    table = list(rows(blocks, result))
    for k in ("primary", "sessions", "leave_block", "leave_flow", "order", "overall"):
        head[k] = result[k]
    head["table"] = table
    head["decomposition"] = {k: avg(x[k] for x in table) for k in ("M", "M3", "IT_M", "H_M", "best_M")}
    head["decomposition"]["fixed_M"] = (
        min(head["primary"]["mean"][k] for k in ("L", "IT")) - head["decomposition"]["M"]
    )
    head["entry"] = {k: avg(p["components"][k]["entry"] / 8 for p in result["blocks"]) for k in ARMS4}
    save(out / "detail.gz", map(wire, result["blocks"]))
    save(out / "impact.gz", map(wire, result["impact"]))
    save(out / "status.gz", [status])
    dump(out / "summary.json", wire(head))
    with (out / "blocks.tsv").open("x") as file:
        print(
            "block",
            "den",
            *ARMS4,
            "G",
            "IT-H",
            "L-H",
            "A-H",
            "M",
            "H-M",
            "IT-M",
            "M3",
            sep="\t",
            file=file,
        )
        for t in table:
            print(
                t["seed"],
                t["den"],
                *[t["C"][k] for k in ARMS4],
                t["G"],
                *[t["versus"][k] for k in ("IT", "L", "A")],
                t["M"],
                t["H_M"],
                t["IT_M"],
                t["M3"],
                sep="\t",
                file=file,
            )
    print("N", len(blocks), head["state"], status["counts"], "unvisited", status["unvisited"])
    if head["state"] == "complete":
        print("G ns", head["primary"]["G"], "sessions", *[s["G"] for s in head["sessions"]])
    return head
