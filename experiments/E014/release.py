"""Bind the original baseline, producing commits, both clean runs and small public evidence."""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import gzip, json, sys, subprocess
from .reference import TIMING, CFG, domain, rows, check, canon, same, unique

BASE = "5630e1b7b642a04a5020e61b55a43db82693bca4"
MATRIX = "421248d98b3403a5427587f29dbd6866b08a8846"
CODE = "091a184810adc572537eb9841f429b0dfe662834"
DATA = Path("results/E014")
INDEX = DATA / "index.json"
SEEDS = ("51503", "92761")


def git(*args, cwd="."):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def files():
    names = git("diff", "--name-only", BASE, "HEAD").splitlines()
    names += [
        "requirements.lock",
        "pyproject.toml",
        "experiments/E012/collect.lock",
        "results/E013/index.json",
        "results/E012/trace/targets.jsonl.gz",
        "results/E012/trace/trees.jsonl.gz",
        "experiments/E012/codes.json",
        "experiments/E012/plan.json",
        "results/E013/work.jsonl.gz",
    ]
    names.extend(git("ls-files", "results/E013/timing").splitlines())
    return {
        name: dict(bytes=Path(name).stat().st_size, sha256=digest(Path(name)))
        for name in names
        if name != str(INDEX)
    }


def outputs(directory):
    def group(sub):
        names = sorted((directory / "run" / sub).glob("*.gz"))
        check(len(names) == 840, sub)
        h = sha256()
        for p in names:
            h.update(canon([p.name, sha256(gzip.decompress(p.read_bytes())).hexdigest()]))
        return h.hexdigest()

    return dict(
        raw=group("raw"),
        replay=group("replay"),
        cells=digest(directory / "run/input.gz"),
        certificates=digest(directory / "bounds.gz"),
    )


def publish(top):
    passed = {}
    for s in SEEDS:
        lines = (top / f"{s}.log").read_text().splitlines()
        check(lines[-1] == "Complete " + s, s)
        line = next(v for v in lines if v.startswith("cells "))
        passed[s] = dict(
            tests=(top / s / "tests.log").read_text().splitlines()[-1],
            selection_ns=int(line.split()[-1]),
            outputs=outputs(top / s),
        )
    same(passed[SEEDS[0]]["outputs"], passed[SEEDS[1]]["outputs"], "seeds")
    index = dict(
        experiment="E014",
        baseline=BASE,
        start=BASE,
        implementation="4baab958bf331cd140b40ed9323aac5912a79678",
        matrix_sha=MATRIX,
        code_sha=CODE,
        red=dict(x.split() for x in Path("experiments/E014/stages.txt").read_text().splitlines()),
        tests=dict(historical=2379, new=177, passed=2556, failed=0, skipped=0),
        versions=dict(
            python="3.12.13", simpy="4.1.2", pytest="9.2.0", uv="0.11.15", torch_model_only="2.7.1"
        ),
        commands=[
            "bash experiments/E014/reproduce.sh " + m
            for m in ["prepare", "case", "current", "model-check"]
        ],
        history=dict(index=125, E012=672, E013=476, replay=323),
        reproduction=passed,
        counts=dict(
            main=768,
            refits=72,
            pairs=816,
            events=521300,
            registered=28260,
            steps=19026,
            selections=9234,
            tokens=40320,
            fixed_certificates=64,
            forced_bound_runs=128,
        ),
        time_units=dict(
            execution="normalized ticks incl. legacy _us fields",
            raw_training="ns",
            selection_ns="wall only",
        ),
        full_logs="current prints a fresh directory. See <seed>/run/raw and <seed>/run/replay. ledger.gz hashes canonical raw JSON.",
        examples=[
            "S01.gz: forced [2,2], forced [3,1]",
            "examples.gz: S02 then S03, each X, Y, X forced to Y at first difference",
        ],
        files=files(),
    )
    INDEX.write_text(json.dumps(index, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def shapes(run):
    # Infer held-out support from the replayed physical jobs, ignoring any reported support count.
    keys = [v["shape"] for k, v in rows(TIMING / "keys.gz") if k.startswith(("hold/V/", "train/V/"))]
    layouts = {canon(x) for x in keys}
    known = {(x["m"], x["S"]) for x in keys}
    stats = defaultdict(list)
    for key, (b, d, g, a, f, p) in domain().items():
        path = run / "replay" / (key.replace("/", "-") + ".gz")
        obj = json.loads(gzip.decompress(path.read_bytes()))
        tag = f"{b}/{d}/{a}/" + ("train" if f in CFG["training"] else "hold")
        for j, v in zip((w for w in obj["works"] if w["stage"] == "V"), obj["bills"], strict=True):
            inputs = json.loads(j["inputs"])
            depths = [[len(p) - len(i["prefix"]) for p in i["paths"]] for i in inputs]
            m = len(inputs)
            shape = dict(m=m, depths=depths, **{k: v[k] for k in ["H", "S", "L", "head", "pad"]})
            stats[tag].append((canon(shape), (m, v["S"]), v["fallback"]))
    ref = json.loads((run / "tables/checks.json").read_bytes())["support"]
    check(ref.keys() == stats.keys(), "support domain")
    for tag, calls in stats.items():
        fine, coarse, fb = zip(*calls)
        same(
            ref[tag],
            dict(
                calls=len(calls),
                fine=sum(v in layouts for v in fine),
                coarse=sum(k in known for k in coarse),
                unique=len(set(fine)),
                unique_fine=len(set(fine) & layouts),
                novel=sorted(set(coarse) - known),
                fallback=sum(fb),
                fallback_keys=sorted({k for _, k, f in calls if f}),
            ),
            tag,
        )


def review(dir):
    idx = json.loads(INDEX.read_bytes())
    same(idx["files"], files(), "published inventory")
    check(dir.name in SEEDS, "seed")
    rev = git("rev-parse", "HEAD", cwd=dir / "source")
    for sha in {rev, git("rev-parse", "HEAD")}:
        git("merge-base", "--is-ancestor", CODE, sha)
        git(
            "diff",
            "--exit-code",
            CODE,
            sha,
            "--",
            "tests",
            "specsim",
            "experiments",
            "requirements.lock",
            "pyproject.toml",
            ":!experiments/E014/report.py",
            ":!experiments/E014/release.py",
        )
    for sha in (*idx["red"].values(), BASE, MATRIX):
        git("merge-base", "--is-ancestor", sha, CODE)
    check(git("status", "--porcelain", cwd=dir / "source") == "", "worktree")
    lines = (dir / "tests.log").read_text().splitlines()
    check(
        lines[-1].startswith("2556 passed in ") and sum(s.startswith("PASSED ") for s in lines) == 2556,
        "tests",
    )
    same(outputs(dir), idx["reproduction"][dir.name]["outputs"], "reproduction")
    run = dir / "run"
    shapes(run)
    book = unique(rows(run / "tables/ledger.gz"), domain())
    for key, r in book.items():
        raw = gzip.decompress((run / "raw" / (key.replace("/", "-") + ".gz")).read_bytes())
        check(sha256(raw).hexdigest() == r["sha256"], key)
    for k, n in [("events", 521300), ("jobs", 28260)]:
        check(sum(r[k] for r in book.values()) == n, k)
    checks = (DATA / "d-run.txt").read_text().splitlines()
    lines = (dir.parent / (dir.name + ".log")).read_text().splitlines()
    check(all(x in lines for x in checks), "run receipts")
    table = subprocess.check_output(
        [sys.executable, "-S", "-m", "experiments.E014.report", str(run / "tables")]
    )
    check(table == Path("reports/E014-tables.md").read_bytes(), "independent table")
    print(
        dir.name,
        rev,
        len(idx["files"]),
        "indexed files, input, replay, held-out support and table verified",
    )


if __name__ == "__main__":
    if sys.argv[1] == "--index":
        publish(Path(sys.argv[2]))
    else:
        review(Path(sys.argv[1]))
