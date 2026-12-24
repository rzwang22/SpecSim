"""Prospective protocol. Capture identity belongs to each launch, not its own source."""

from pathlib import Path
from experiments.E023.integrity import ROOT as PREVIOUS, one, check, same, decode, sha, exact, wire
from .strict import BASE, BASE_TREE, files, git, verify_code

ROOT = Path("results/E024")
HERE = Path("experiments/E024")
FILE = HERE / "plan.json"


def design():
    inherited = decode(Path("experiments/E023/plan.json").read_bytes())["freeze"]
    paths = {Path(name) for name in inherited}
    paths.update((HERE / "preflight.py", HERE / "bench.sh"))
    paths.update(p for p in Path("experiments").glob("E0*/**/*.py") if "E024" not in p.parts)
    paths.update(
        HERE / (x + ".py")
        for x in "analysis audit collect fit individual isolation matrix oracle people post protocol reader schedule schedule_ref stats_ref strict train_ref".split()
    )
    paths.update(Path("tests") / f"test_e024_{n}.py" for n in ("a0", "a", "b", "c", "d"))
    paths.update(
        Path(n)
        for n in (
            "docs/design/E024.md",
            "docs/design/E024-D.md",
            "docs/tasks/SpecSim-E024.md",
            "results/E023/acquisition.json",
            "experiments/E023/plan.json",
        )
    )
    paths.update(
        ROOT / name
        for name in ("training.json", "order.tsv", "schedule.gz", "index.gz", "forecast.json")
    )
    return dict(
        version="E024/1",
        base=BASE,
        tree=BASE_TREE,
        freeze={str(k): sha(k) for k in sorted(paths)},
        models=decode(Path("experiments/E019/plan.json").read_bytes())["models"],
        cpu=one(PREVIOUS / "cpu/s1/env.gz"),
        machine="Apple M4",
        clock="wall thread process process thread wall",
        decisions="same 92 public IDs; same E023 D1=1994; m/S curve; tau=0; FIFO=2; 12 tokens; arrivals 0,0,6000,11000",
        fit="E023 all windows. maximize mean L minus IT gain, strict quote gap above largest maximizing threshold; C positive group sum",
        roles="ILHCTQ",
        sessions=6,
        blocks=24,
        warm=72,
        warm_den=7000000,
        calibration="5x85 per block, median of medians per 5000 ticks",
        runs=6624,
        requests=26496,
        forecast=decode((ROOT / "forecast.json").read_bytes()),
        retry="only exact OSError before 276 complete returns, validated prefix, keep both attempts, at most once same process, never resample",
        primary="ns; average two mirrors, sum streams, mean six; min(I,L,H,C)-T strictly positive; all ties",
        decision="output or visited mismatch invalid; path drift exploratory; score-only differences valid. H,C total/diff/combo >0, Q-T and B_T>0. Stable also requires both halves, six omissions and every matching single work swap positive.",
        missing="null primary if incomplete, retain evidence. No optional stopping or outlier removal.",
    )


def checked():
    import platform, subprocess

    check(
        platform.python_version() == "3.12.13"
        and subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        == "Apple M4",
        "backend",
    )
    same(design(), decode(FILE.read_bytes()), "contract")
    return list(exact(ROOT / "schedule.gz", 6))


def provenance(meta, revision, tree, formal):
    same([meta["revision"], meta["tree"]], [revision, tree], "source version")
    return "sealed" if formal else "new"


def index(folder):
    first = one(folder / "s1/launch.gz")
    return dict(revision=first["revision"], tree=first["tree"], sha256=files(folder))


def bind(folder, formal):
    actual = index(folder)
    if formal:
        rel = "results/E024/acquisition.json"
        commit = git("log", "--diff-filter=A", "--format=%H", "HEAD", "--", rel).decode().split()
        check(len(commit) == 1, "unique archive")
        record = decode(git("show", commit[0] + ":" + rel))
        same(actual, record, "sealed raw bytes")
        check(git("rev-parse", commit[0] + "^").decode().strip() == record["revision"], "freeze parent")
    else:
        record = actual
    rev, tree = record["revision"], record["tree"]
    check(
        all(
            type(k) is str and len(k) == 40 and all(c in "0123456789abcdef" for c in k)
            for k in (rev, tree)
        ),
        "git id",
    )
    verify_code(rev, tree, FILE)
    for s in range(1, 7):
        launch = one(folder / f"s{s}/launch.gz")
        label = provenance(launch, rev, tree, formal)
        same(launch["plan"], sha(FILE), "versioned plan")
        same(one(folder / f"s{s}/env.gz"), one(PREVIOUS / "cpu/s1/env.gz"), "backend")
    return label, actual


if __name__ == "__main__":
    from experiments.E013.work import dump

    dump(FILE, design())
    checked()
