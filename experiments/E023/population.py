"""Generate all trajectories by submitting real work through the original engine."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
import sys, os
from experiments.E019.collect import corpus, PLAN, pack
from experiments.E018.inputs import config as template, TIER
from experiments.E016.fit import fit
from experiments.E018.matrix import stats
from experiments.E018.event_check import inspect
from experiments.E013.work import save
from specsim.priced import execute
from specsim.staged import Layers
from specsim.priced_replay import tokens
from .integrity import check, same, digest, sha


def codes():
    return map("".join, product("12345678", repeat=4))


def mapping(f):
    check(type(f) is str and len(f) == 4 and all(x in "12345678" for x in f), "label")
    return {f + c: "N0" + k + c for k, c in zip(f, "ABCD")}


def fees():
    return [x for x, _ in fit()[0].cells]


def config(f, rule, case):
    origins = mapping(f)
    args = template("S01", rule, 1994, 1994, 0, case=case)
    bank = {}
    for r, (i, name) in zip(args["requests"], origins.items(), strict=True):
        data = corpus()[name]
        y = pack(data["tokens"])
        r.update(
            id=i,
            source_id=name,
            input_ids=list(data["ids"]),
            prompt_tokens=len(data["ids"]),
            prompt=PLAN["prompts"][name],
            private_target=y,
        )
        for n, row in enumerate(data["draft"]):
            bank[i, y[:n]] = [
                (pack([e["id"]]), e["u"] // 1000) for e in sorted(row["edges"], key=lambda e: e["rank"])
            ]
    args.update(
        source=Layers(bank, None),
        deadlines={f + i[-1]: u for i, u in args["deadlines"].items()},
        secondary={i: dict(first_budget_us=a, period_us=p) for i, (a, p) in zip(origins, TIER)},
    )
    return args


def record(raw, source):
    x = stats(raw, source)
    same(inspect(raw, {}), x, "event replay")
    log = raw["events"]
    shapes = Counter()
    rounds = []
    for e in log:
        if e["event"] == "start" and e["stage"] == "V":
            z = e["execution"]
            shapes[f"{len(z['H'])}/{z['S']}"] += 1
            rounds.append(
                dict(
                    key=e["physical_key"],
                    members=e["members"],
                    length=z["H"],
                    chosen=[
                        [tokens(path[len(v["prefix"]) :])[0] for path in v["paths"]]
                        for v in e["inputs"]
                    ],
                    width=z["S"],
                    band=z["band"],
                    ticks=z["ticks"],
                    commit=[],
                )
            )
        elif e["event"] == "commit":
            rounds[-1]["commit"].append(tokens("".join(e["tokens"])))
    d = x["jobs"]["D1"]
    check(d * 1994 + sum(r["ticks"] for r in rounds) == x["ticks"], "price")
    return dict(
        t=x["ticks"],
        d=d,
        v=len(rounds),
        d_fee=d * 1994,
        v_fee=x["ticks"] - d * 1994,
        shapes=dict(shapes),
        single=sum(len(r["members"]) == 1 for r in rounds),
        heads=sum(len(r["members"]) * r["width"] for r in rounds),
        length=sum(sum(r["length"]) for r in rounds),
        candidates=sum(e["event"] == "pending" for e in log),
        accepted=sum(e["event"] == "accept" for e in log),
        selected=sum(len(z) for r in rounds for z in r["chosen"]),
        projection=digest(x),
        rounds=rounds,
        events=len(log),
        jobs=len(raw["registrations"]),
    )


def run(f, rule, case):
    raw = execute(**config(f, rule, case))
    return raw, record(raw, mapping(f))


def delta(i, l):
    d = l["d"] - i["d"]
    v = l["v"] - i["v"]
    p = l["t"] - i["t"]
    return [
        d,
        v,
        p,
        "L" if p <= 0 else "IT",
        "L" if v < 0 else "IT",
        "L" if d * 1994 + 5000 * v < 0 else "IT",
    ]


def pair(x):
    f, out = x
    rows = []
    for a in ("IT", "L"):
        key = f + "-" + a
        raw, r = run(f, a, key)
        path = out / "raw" / (key + ".gz")
        save(path, [raw])
        row = {k: v for k, v in r.items() if k != "rounds"}
        rows.append(dict(row, raw=sha(path), path=digest(r["rounds"])))
    return [f, *rows, delta(*rows)]


def generate(out):
    (out / "raw").mkdir(parents=True)
    rows = []
    with ProcessPoolExecutor(max_workers=int(os.getenv("SPECSIM_WORKERS", "4"))) as pool:
        for row in pool.map(pair, ((f, out) for f in codes()), chunksize=8):
            rows.append(row)
            if len(rows) % 512 == 0:
                print("pairs", len(rows), flush=True)
    save(out / "enumeration.gz", rows)
    with (out / "omega.txt").open("x") as dest:
        for f, i, l, d in rows:
            if d[:2] == [2, -1]:
                print(f, file=dest)
    print(
        "event replay",
        len(rows) * 2,
        *[sum(r[k] for _, i, l, _ in rows for r in (i, l)) for k in ("events", "jobs")],
    )


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
