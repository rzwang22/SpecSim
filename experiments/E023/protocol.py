"""Immutable prospective contract. The commit and tree live in each launch, outside this hash."""

from pathlib import Path
from experiments.evidence import decode
from experiments.E013.work import dump
from .integrity import BASE, HERE, ROOT, exact, sha, same
from .plan import build, forecast
from .order import validate

FILE = HERE / "plan.json"


def design():
    inputs = [
        Path(p)
        for p in (
            "requirements.lock",
            "experiments/E012/collect.lock",
            "experiments/E019/plan.json",
            "results/E019/trace.gz",
            "results/E019/work.gz",
            "docs/tasks/SpecSim-E023.md",
            "docs/design/E023.md",
            "experiments/E013/backend.py",
            "experiments/E020/wall.py",
            "experiments/E021/live.py",
            "experiments/E021/metrics.py",
            "experiments/E022/analysis.py",
            "experiments/E022/oracle.py",
            "experiments/E022/reader.py",
        )
    ]
    inputs += list(Path("specsim").glob("*.py"))
    inputs += [
        HERE / (n + ".py")
        for n in "analysis integrity entry reader oracle order plan route population reference collect protocol post".split()
    ]
    inputs += [
        ROOT / p
        for p in (
            "omega.txt",
            "enumeration.gz",
            "forecast.json",
            "schedule.gz",
            "order.tsv",
            "roles.gz",
        )
    ]
    inputs += [Path("tests/test_e023_" + n + ".py") for n in ("a0", "a", "b", "c")]
    return dict(
        version="E023/1",
        base=BASE,
        freeze={str(p): sha(p) for p in sorted(inputs)},
        environment="CPython 3.12.13 CPU FP32 eager deterministic 1 thread no KV",
        models=decode(Path("experiments/E019/plan.json").read_bytes())["models"],
        arrivals=[0, 0, 6000, 11000],
        limit=12,
        fee="E014 width m/S, D1 1994, switch 0, IT/L with tree_rate",
        selection="delta D1=2, delta V=-1; P min with L on tie; reverse R",
        roles="ILHR",
        sessions=8,
        blocks=32,
        streams=5888,
        requests=23552,
        warm=64,
        warm_den=7000000,
        calibration="85 x 5 per block, median of key medians as ns for 5000 ticks",
        clocks=["wall", "thread", "process", "process", "thread", "wall"],
        retry="only OSError before 184 completed, verify prefix twice, same process, at most one repeat",
        primary="mean mirrors, sum 92, mean 8, min(I,L)-H in raw ns, retain ties",
        required="all blocks and comparable outputs; no censoring or imputation",
        increment="G, absolute call-group G_count, J=(R-H)/2, D=(MR-MH)/2, G_comb all positive; aligned through q, selection, keys, access, output",
        analysis="fixed H/R; omit sessions, streams, source exposures; matched single mirror total swap; all timed token deadlines",
        predicted=forecast()["totals"],
    )


def checked():
    same(decode(FILE.read_bytes()), design(), "contract")
    plans = list(exact(ROOT / "schedule.gz", 8))
    same(plans, build(), "schedule")
    same(decode((ROOT / "forecast.json").read_bytes()), forecast(), "tables")
    validate(plans)
    return plans


if __name__ == "__main__":
    dump(FILE, design())
    checked()
