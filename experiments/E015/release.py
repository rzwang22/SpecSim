"""Source and regeneration receipts. Avoid self-references in the public index."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json, subprocess, sys
from experiments.E014.reference import check, same, canon, estimate, CFG
from .independent import F, TR, HO, D, T, G, K, B
from .report import derive
from .authorities import closed
from .audit import freeze
from experiments.E014.reference import rows
from itertools import product

BASE = "7cd2893cc475d66850965657a113f7ba7d8f9717"
CODE = "8c4973914fd0a779ab93a8dac873f1130c328efc"
TRAINING = "d79ff83ab8d5a6786c2022dda7c14080fa77d181"
FROZEN = "6e7d0befb6bd338acfbea54ac8744b8b9659c779"
MATRIX = "1cd0c5868a8e47f9543147f6dc13d0ba6c32a643"
OLD = dict(
    E012="0687daee814ada199672927965d6434a7d6d0a3d",
    E013="5630e1b7b642a04a5020e61b55a43db82693bca4",
    E014=BASE,
)
DATA = Path("results/E015")
INDEX = DATA / "index.json"
CONFIG = Path("experiments/E015/plan.json")


def git(*args):
    return subprocess.check_output(["git", *args])


def identity(buf):
    return dict(bytes=len(buf), sha256=sha256(buf).hexdigest())


def files():
    changed = git("diff", "--name-only", BASE, "HEAD").decode().splitlines()
    deps = (
        git(
            "ls-files",
            "requirements.lock",
            "pyproject.toml",
            "AGENTS.md",
            "results/E01[234]/index.json",
            "results/E012/trace/*.gz",
            "results/E013/timing/*.gz",
            "experiments/E012/plan.json",
            "experiments/E012/codes.json",
            "experiments/E012/collect.lock",
            "experiments/E014/plan.json",
        )
        .decode()
        .splitlines()
    )
    return {n: identity(Path(n).read_bytes()) for n in sorted(set(changed + deps) - {str(INDEX)})}


def snapshot():
    return dict(
        base=BASE,
        flows=F,
        train=TR,
        hold=HO,
        d=D,
        tau=T,
        terms=CFG["terms"],
        arrival=CFG["arrival"],
        rules=K,
        arms=["R", "J"],
        selection="tree_rate",
        admission="fill",
        m=2,
        cap=3,
        budget=4,
        limit=12,
        clock="normalized ticks",
        bins=[8, 16, 24],
        pricing={str(i): estimate(i) for i in (0, *B)},
        masks=dict(min=0, max=255, order=["sum", "bit_count", "value"], training=["equal", 0]),
        sensitivity=dict(blocks=B, d=[3000, 4902], tau=0, terms=["tiered"], rules=K[:3], flows=HO),
        extensions=dict(threshold=[37, 38], zero_cross=[67, 68]),
    )


def provenance():
    history = {}
    for stage, rev in OLD.items():
        git("merge-base", "--is-ancestor", rev, "HEAD")
        book = json.loads(git("show", rev + ":results/" + stage + "/index.json"))["files"]
        for name, rec in book.items():
            same(identity(git("show", rev + ":" + name)), rec, name)
        history[stage] = dict(sha=rev, checked=len(book))
    return history


def outputs(root):
    files = sorted((root / "raw").rglob("*.gz"))
    check(len(files) == 5588, "raw count")
    return dict(
        count=len(files),
        hash=sha256(
            canon([(p.relative_to(root).as_posix(), identity(p.read_bytes())) for p in files])
        ).hexdigest(),
        stable={p.name: identity(p.read_bytes()) for p in root.glob("*") if p.is_file()},
    )


def write(p, x):
    with p.open("x") as f:
        f.write(json.dumps(x, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def actual(index, root):
    same(files(), index["files"], "release files")
    same(provenance(), index["history"], "history")
    same(json.loads(CONFIG.read_bytes()), snapshot(), "plan")
    for rev in [BASE, TRAINING, FROZEN, MATRIX, CODE, *index["red"].values()]:
        git("merge-base", "--is-ancestor", rev, "HEAD")
    git(
        "diff",
        "--exit-code",
        CODE,
        "HEAD",
        "--",
        "specsim",
        "tests",
        "experiments",
        ":!experiments/E015/plan.json",
        ":!experiments/E015/report.py",
        ":!experiments/E015/red.sh",
        ":!experiments/E015/release.py",
        ":!experiments/E015/stages.txt",
    )
    same(outputs(root), index["outputs"], "reproducible output")
    for name in index["outputs"]["stable"]:
        check((root / name).read_bytes() == (DATA / name).read_bytes(), name)
    training = rows(root / "training.gz")
    check(all(r["drain"] == closed(r["f"], r["d"], r["w"]) for r in training), "all objective values")
    with TemporaryDirectory() as tmp:
        derive(root, Path(tmp))
        for p in Path(tmp).iterdir():
            target = (Path("reports") if p.suffix == ".md" else DATA) / p.name
            check(p.read_bytes() == target.read_bytes(), str(target))
    print(
        "E015 fixed content",
        len(index["files"]),
        "files and",
        len(training),
        "independent training values",
        index["outputs"]["hash"],
    )


def create(out):
    first = outputs(out / "51503/formal")
    same(first, outputs(out / "92761/formal"), "dual")
    for seed in ("51503", "92761"):
        check("Complete " + seed in (out / (seed + ".log")).read_text().splitlines(), seed)
        check(git("-C", str(out / seed / "source"), "rev-parse", "HEAD").strip().decode() == CODE, seed)
        check(
            (out / seed / "tests.log").read_text().splitlines()[-1].startswith("2687 passed in "), seed
        )
    data = dict(
        experiment="E015",
        repository="https://github.com/rzwang22/SpecSim",
        branch="exp/e015",
        base=BASE,
        start=BASE,
        training_sha=TRAINING,
        freeze_sha=FROZEN,
        matrix_sha=MATRIX,
        code_sha=CODE,
        red=dict(line.split() for line in Path("experiments/E015/stages.txt").read_text().splitlines()),
        versions=dict(python="3.12.13", simpy="4.1.2", pytest="9.2.0", uv="0.11.15"),
        seeds=[51503, 92761],
        tests=dict(historical=2556, added=131, passed=2687, failed=0, skipped=0),
        commands=[
            "bash experiments/E015/reproduce.sh " + s
            for s in ("prepare", "case", "current", "diagnose")
        ]
        + ["bash experiments/E015/red.sh"],
        history=provenance(),
        outputs=first,
        files=files(),
    )
    actual(data, out / "51503/formal")
    write(INDEX, data)


if __name__ == "__main__":
    if sys.argv[1] == "--plan":
        write(CONFIG, snapshot())
    elif sys.argv[1] == "--index":
        create(Path(sys.argv[2]))
    else:
        actual(json.loads(INDEX.read_bytes()), Path(sys.argv[1]))
