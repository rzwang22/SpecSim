"""Pre-measurement manifest. Rebuild only from P and fixed model inputs."""

from random import Random
from collections import Counter
from pathlib import Path
import sys
from experiments.E013.work import save
from experiments.E013.bench import mapping
from experiments.E012.codec import PLAN
from specsim.priced import physical, codes, digest
from .matrix import trial, key, label, P

DATA = Path(__file__).resolve().parents[2] / "results/E018"
BENCH = P["bench"]


def freeze():
    jobs = []
    keys = {}
    copies = {}
    for f in P["flows"]:
        for r in BENCH["rules"]:
            k = key(f, r, P["main"], P["main"], 0)
            x, _ = trial(k)
            for e in x["events"]:
                if e["event"] != "start":
                    continue
                s = e["stage"]
                entries = e["queries" if s == "D1" else "inputs"]
                bindings = e["bindings"]
                desc = physical(s, bindings, entries)
                token = e["physical_key"]
                if digest(desc) != token or keys.setdefault(token, desc) != desc:
                    raise ValueError("physical")
                logical = [
                    s,
                    [
                        [src, len(row[0]) - len(prompt), row[1]]
                        for (_, src, prompt), row in zip(bindings, desc[2], strict=True)
                    ],
                ]
                jobs.append(
                    dict(
                        case=label(k),
                        step=e["step"],
                        stage=s,
                        key=token,
                        logical=logical,
                        pred=e["charged"],
                    )
                )
                if e["step"] == 1 and [r, s] in BENCH["replicas"]:
                    copies[f + "-" + s] = token
    calibration, links = mapping()
    refs = sorted(
        {
            i
            for (case, j, s), i in links.items()
            if s == "V"
            and i.startswith("train/V/")
            and "-ar_single#" in case
            and len(calibration[i]["members"]) == 2
        }
    )
    cal = {k: [[m["x"], m["paths"]] for m in calibration[k]["members"]] for k in refs}
    tasks = sorted(keys) + refs + sorted(copies)
    order = []
    for b in BENCH["blocks"]:
        rng = Random(b)
        for j in range(BENCH["pairs"]):
            run = list(tasks)
            rng.shuffle(run)
            order.append([b, j, run])
    return dict(
        models=PLAN["models"], protocol=BENCH, keys=keys, cal=cal, copies=copies, order=order, jobs=jobs
    )


def summary(obj):
    print("jobs", dict(Counter(x["stage"] for x in obj["jobs"])))
    print(
        "logical",
        dict(Counter(x[0] for x in {digest(j["logical"]): j["logical"] for j in obj["jobs"]}.values())),
    )
    print("physical", dict(Counter(x[1] for x in obj["keys"].values())))
    print(len(obj["cal"]), len(obj["copies"]), sum(len(row) for b, j, row in obj["order"]), digest(obj))


if __name__ == "__main__":
    obj = freeze()
    summary(obj)
    save(Path(sys.argv[1]), [obj])
