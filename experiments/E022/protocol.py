"""Only the hashed, frozen schedule may drive a new collection."""

from experiments.E013.work import dump, save
from .format import HERE, BASE, ROOT, ARMS, sha, same, decode, read, Path
from .schedule import schedule
from .independent import assignment

FILE = HERE / "plan.json"
ORDER = HERE / "schedule.gz"


def design():
    files = [
        Path(p)
        for p in (
            "requirements.lock",
            "experiments/E012/collect.lock",
            "experiments/E019/plan.json",
            "results/E019/trace.gz",
            "results/E019/work.gz",
            "results/E020/forecast.tsv",
            "experiments/E020/wall.py",
            "experiments/E013/backend.py",
            "experiments/E021/live.py",
            "experiments/E021/collect.py",
            "experiments/E021/mapping.py",
            "experiments/E021/metrics.py",
            "specsim/engine.py",
            "specsim/priced.py",
            "specsim/staged.py",
            "specsim/switch_rules.py",
            "docs/tasks/SpecSim-E022.md",
        )
    ]
    files.extend([ORDER, ROOT / "prices.tsv", ROOT / "order.tsv", ROOT / "forecast.gz"])
    files.extend(
        HERE / (module + ".py")
        for module in "schedule entry collect format protocol reader oracle independent finite matrix".split()
    )
    return dict(
        schema="SpecSim-E022-1",
        base=BASE,
        roles=list(ARMS),
        models=decode(Path("experiments/E019/plan.json").read_bytes())["models"],
        freeze={str(p): sha(p) for p in files},
        quote=dict(
            D1=1994,
            tau=0,
            source="6ebe4f9da91bb4140e06670b04a4a9d013527609",
            panel="P/0",
            tie=["L", "IT"],
        ),
        clocks=["wall", "thread", "process", "process", "thread", "wall"],
        attempt=dict(
            error="OSError",
            limit=2,
            minimum_completed=0,
            maximum_completed=63,
            required="dual prefix validation",
        ),
        sessions=7,
        blocks=56,
        calibrations=23800,
        warm=56,
        warm_den=7000000,
        streams=3584,
        requests=14336,
        primary="mean_b(sum_f(mean_r(Q-H)))",
        unit="ns",
        direction="strictly positive means H is faster",
        support="J > 0 and J_diff > abs(J_same) and K > 0 and D > 0",
        denominator=56,
        required="all attempts and complete comparable outputs",
        intervention="same flow/role/step/stage/key, one total, paired mirror",
    )


def checked():
    same(decode(FILE.read_bytes()), design(), "frozen contract")
    plan = read(ORDER)
    same(plan, schedule(), "order")
    assignment(plan)
    return plan


if __name__ == "__main__":
    save(ORDER, schedule())
    dump(FILE, design())
    checked()
