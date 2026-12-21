"""Materialize fixed integer inputs. The fitting entry can receive a train-only directory."""

from functools import cache
from pathlib import Path
import gzip, json
from hashlib import sha256
from experiments.E012.codec import PLAN, pack, canonical
from experiments.E012.adapter import publish, read
from experiments.E013.work import E12, CODES, DATA
from experiments.E014.fit import train, TRAIN, HOLD, BLOCKS
from specsim.routing import execute, manifest, Rule

FLOWS = tuple(sorted(TRAIN + HOLD))
DS = (2000, 3000, 4000, 4902)
TAUS = (0, 125, 500, 1250)
TERMS = ("equal", "tiered")
RULES = ("A", "S", "mask", "alternate")
ARR = (0, 0, 6000, 11000)
TIER = ((7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000))


@cache
def rate(block=0, folder=DATA / "timing"):
    return train(block or None, folder)[0]


@cache
def inputs(flows=FLOWS, folder=E12 / "trace"):
    groups = {f + s: [] for f in flows for s in "ABCD"}
    for r in read(folder, "trees"):
        if r["id"] in groups:
            groups[r["id"]].append(r)
    targets = {}
    for r in read(folder, "targets"):
        i = r["id"]
        if i in groups:
            if i in targets or r["binding"] != CODES[i]["binding"]:
                raise ValueError("target")
            targets[i] = pack(r["tokens"])
    result = {f: [] for f in flows}
    for i, rows in groups.items():
        y = targets[i]
        draft, score = publish(rows, i, CODES[i]["binding"], 12)
        if len(y) != 12 or "␃" in y or set(draft) != {y[:n] for n in range(12)}:
            raise ValueError("outside fixed domain")
        result[i[:3]].append(
            dict(
                id=i,
                arrival_us=ARR["ABCD".index(i[-1])],
                limit=12,
                method="tree",
                budget=3,
                capacity=4,
                depth=2,
                goal=0,
                phase_cap=0,
                prompt=PLAN["prompts"][i],
                prompt_tokens=len(CODES[i]["ids"]),
                private_target=y,
                drafts=draft,
                scores=score,
            )
        )
    return result


def arguments(case, f, d, tau=0, g="equal", rule="A", w=0, block=0, *, data=None, curve=None):
    req = (data or inputs())[f]
    deadlines = {
        r["id"]: dict(first_budget_us=a, period_us=b)
        for r, (a, b) in zip(req, TIER if g == "tiered" else [(14000, 6000)] * 4, strict=True)
    }
    return dict(
        case=case,
        requests=req,
        d=d,
        deadlines=deadlines,
        tau=tau,
        rule=Rule(rule, w),
        curve=curve or rate(block),
    )


def run(args, out=None, controls=None):
    plan = manifest(args, controls) if controls is not None else None
    events, jobs = execute(**args, plan=plan)
    if not events[-1]["covered"]:
        raise ValueError("incomplete")
    raw = dict(events=events, registrations=jobs, plan=plan)
    data = canonical(raw).encode()
    if out:
        path = Path(out) / "raw" / (args["case"] + ".gz")
        path.parent.mkdir(parents=True, exist_ok=True)
        with (
            path.open("xb") as f,
            gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0, compresslevel=1) as z,
        ):
            z.write(data)
    return raw, dict(
        case=args["case"], sha=sha256(data).hexdigest(), events=len(events), jobs=len(jobs)
    )
