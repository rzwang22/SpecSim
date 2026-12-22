"""Freeze before loading a network. E019 rates never see new timings."""

from pathlib import Path
import random, json
from experiments.E013.work import read, dump, sha
from experiments.E019.collect import PLAN

HERE = Path(__file__).parent
DATA = Path("results/E020")
OLD = DATA.parent / "E019"
ARMS = ["A", "L", "IT"]
N = [f"N0{i}" for i in range(1, 9)]


def make():
    keys = sorted(read(OLD / "work.gz")[0]["cal"])
    schedules = []
    for j in range(3):
        seed = 20001 + j
        flows = N.copy()
        random.Random(seed).shuffle(flows)
        arms = ARMS[j:] + ARMS[:j]
        order = [[f, a, n // 3] for f in flows for n, a in enumerate(arms + arms[::-1])]
        gen = random.Random(seed)
        cal = []
        for _ in range(5):
            cal.append(keys.copy())
            gen.shuffle(cal[-1])
        schedules.append(dict(seed=seed, cal=cal, order=order))
    files = (
        [OLD / n for n in ("trace.gz", "work.gz", "cpu.gz", "prediction.gz")]
        + [
            DATA / "forecast.tsv",
            DATA / "jobs.gz",
            Path("requirements.lock"),
            Path("experiments/E012/collect.lock"),
            Path("experiments/E019/plan.json"),
        ]
        + [Path(f"experiments/E020/{n}.py") for n in ("wall", "analysis", "plan")]
    )
    return dict(
        blocks=schedules,
        warm=[[f, a] for f in N[:2] for a in ARMS],
        models=PLAN["models"],
        tie=ARMS,
        primary=dict(arms=ARMS[1:], tau=0, flows=N, choice="IT"),
        sha256={str(p): sha(p) for p in files},
    )


def check():
    p = json.loads((HERE / "plan.json").read_bytes())
    if make() != p:
        raise ValueError("protocol drift")
    return p


if __name__ == "__main__":
    dump(HERE / "plan.json", make())
