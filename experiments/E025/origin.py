"""Prospective order and provenance. Neither the input reference nor the aggregator."""

from pathlib import Path
from random import Random
import platform, subprocess
from experiments.E023.integrity import sha, same, check, decode, exact, one
from experiments.E024.strict import git, files, verify_code
from .checkout import scope, BASE, TREE

ROOT = Path("results/E025")
PLAN = ROOT / "plan.json"
SEAL = ROOT / "acquisition.json"
RULES = ("A", "L", "IT")
FLOWS = tuple(str(i) * 4 for i in range(1, 9))


def schedule():
    order = []
    units = [(r, f) for r in RULES for f in FLOWS]

    def group(s, kind, specs):
        for j, (r, f, b, m) in enumerate(specs):
            order.append(dict(uid=[s, kind, j], rule=r, flow=f, arm=b, mirror=m))

    group(0, "diag", [(r, f, b, -1) for r, f in units for b in "UK"])
    for n in range(6):
        group(n + 1, "warm", [(r, FLOWS[0], b, -1) for r in RULES for b in "UK"])
        seq = list(range(len(units)))
        Random(25001 + n).shuffle(seq)
        group(
            n + 1,
            "run",
            [(*units[j], b, k // 2) for j in seq for k, b in enumerate(("UKKU", "KUUK")[(j + n) % 2])],
        )
    return order


def design():
    paths = {Path(p) for p in decode(Path("experiments/E024/plan.json").read_bytes())["freeze"]}
    for directory, pattern in (
        ("specsim", "*.py"),
        ("experiments", "E0*/**/*.py"),
        ("tests", "test_e025_*.py"),
        ("docs/design", "E025*.md"),
    ):
        paths.update(Path(directory).glob(pattern))
    paths.update(
        Path(p)
        for p in (
            "docs/tasks/SpecSim-E025.md",
            "experiments/E025/bench.sh",
            "experiments/E012/collect.lock",
            "requirements.lock",
            "results/E019/trace.gz",
        )
    )
    paths.update(ROOT / k for k in ("paths.gz", "schedule.gz", "bills.gz", "totals.json", "rounds.gz"))
    return dict(
        version="E025/1",
        base=BASE,
        tree=TREE,
        freeze={str(p): sha(p) for p in sorted(paths)},
        models=decode(Path("experiments/E019/plan.json").read_bytes())["models"],
        cpu=one(Path("results/E024/cpu/s1/env.gz")),
        backend="Apple M4 CPython 3.12.13 FP32 eager single thread. D1 excluded. K only target DynamicCache.",
        alert="first row or top1 differs or any margin <=.001 or any max abs >=.001: FP64 full trees, serial alerted rows. No correction.",
        primary="G_L ns mean six sums of eight mirror means U-K; fraction of mean U. Zero ties. Secondary A IT L-A IT-A.",
        gate="all visited and output agree, finite, all owners and paths and windows complete; otherwise null. Any unvisited flip conditional. Direction requires 6+2+6 strict positive.",
        raw="one batch, s0 diagnostics then sessions 1:6 sequential. No retries or trim. Empty reads retained. Outer wall, start to end.",
        random="25001+s for s=0..5; UKKU if (s+j) even else KUUK using original ordinal j",
        analysis="See docs/design/E025-C.md and E025-model.md. 48 diag, 36 warm, 576 paid windows; 11088 paid V.",
    )


def preflight(revision, tree):
    check(
        platform.python_version() == "3.12.13"
        and subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        == "Apple M4",
        "host",
    )
    check(
        not git("status", "--porcelain") and git("rev-parse", "HEAD").decode().strip() == revision,
        "checkout",
    )
    check(git("rev-parse", "HEAD^{tree}").decode().strip() == tree, "tree")
    scope()
    contract = decode(PLAN.read_bytes())
    check(git("show", revision + ":" + str(PLAN)) == PLAN.read_bytes(), "plan")
    for p, h in contract["freeze"].items():
        check(sha(Path(p)) == h, p)
    same(list(exact(ROOT / "schedule.gz", 660)), schedule(), "schedule")


def inventory(root):
    raw = files(root)
    names = {"batch.gz"}
    for s in range(7):
        for k in ["launch", "end", "runs", "env"] + (["warm"] if s else ["details", "precision"]):
            names.add(f"s{s}/{k}.gz")
    same(sorted(raw), sorted(names), "batch inventory")
    batch = one(root / "batch.gz")
    return dict(revision=batch["revision"], tree=batch["tree"], sha256=raw)


def collected():
    (commit,) = git("log", "--diff-filter=A", "--format=%H", "HEAD", "--", SEAL).decode().split()
    return commit


def bind(folder, formal):
    idx = inventory(folder)
    rev, tree = idx["revision"], idx["tree"]
    if formal:
        commit = collected()
        same(idx, decode(git("show", commit + ":" + str(SEAL))), "submitted bytes")
        check(git("rev-parse", commit + "^").decode().strip() == rev, "preregistration parent")
    for x in (rev, tree):
        check(type(x) == str and len(x) == 40 and all(c in "0123456789abcdef" for c in x), "identity")
    check(git("merge-base", rev, "HEAD").decode().strip() == rev, "revision lineage")
    h = verify_code(rev, tree, PLAN)
    for p in [folder / "batch.gz"] + [folder / f"s{j}/launch.gz" for j in range(7)]:
        row = one(p)
        same([row[k] for k in ("revision", "tree", "plan")], [rev, tree, h], str(p))
    return "sealed" if formal else "new"


if __name__ == "__main__":
    from experiments.E013.work import save, dump

    save(ROOT / "schedule.gz", schedule())
    dump(PLAN, design())
