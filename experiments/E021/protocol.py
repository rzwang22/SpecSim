"""All ordered assignments and model identities, frozen before either session."""

from pathlib import Path
from experiments.E013.work import dump, sha
from experiments.E019.collect import PLAN
from experiments.evidence import decode
from .mapping import freeze, ROOT
from .schedule import schedules

FILE = Path("experiments/E021/plan.json")


def design():
    pinned = [
        Path(x)
        for x in (
            "requirements.lock",
            "experiments/E012/collect.lock",
            "experiments/E019/plan.json",
            "experiments/E020/plan.json",
            "results/E019/trace.gz",
            "results/E019/work.gz",
            "results/E020/forecast.tsv",
            "results/E021/mapping.json",
            "docs/tasks/SpecSim-E021.md",
            "experiments/evidence.py",
            "experiments/E013/backend.py",
            "experiments/E020/wall.py",
            "experiments/E020/actual.py",
            "specsim/staged.py",
            "specsim/switch_rules.py",
            "specsim/engine.py",
        )
    ]
    pinned.extend(
        FILE.parent / (u + ".py")
        for u in "live route schedule mapping metrics past protocol collect scoring".split()
    )
    return dict(
        schema="SpecSim-E021-1",
        sessions=schedules(),
        mapping=freeze(),
        models=PLAN["models"],
        primary=dict(
            arms=["L", "IT"],
            challenger="H",
            fee=0,
            weight="equal",
            estimator="min(mean(L),mean(IT))-mean(H)",
            blocks=12,
            unit="ns",
            required="complete and comparable",
            strict_direction=True,
        ),
        interruption=dict(retry="OSError before block completion", attempts=2),
        order="wall thread process process thread wall",
        warm_den=7_000_000,
        sha256={str(p): sha(p) for p in pinned},
    )


def checked():
    plan = decode(FILE.read_text())
    if plan != design() or plan["mapping"] != decode((ROOT / "mapping.json").read_text()):
        raise ValueError("frozen contract")
    return plan


if __name__ == "__main__":
    dump(FILE, design())
