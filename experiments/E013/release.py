"""Check the published archive against a new current run, independently of wall time."""

import gzip
import json
import subprocess
import sys
from hashlib import file_digest
from pathlib import Path

from .work import DATA


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def git(*args, cwd="."):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def check_index(run):
    idx = json.loads((DATA / "index.json").read_bytes())
    assert run.name in idx["reproduction"]
    for name, meta in idx["files"].items():
        path = Path(name)
        assert path.stat().st_size == meta["bytes"] and digest(path) == meta["sha256"], name
    rev = git("rev-parse", "HEAD", cwd=run / "source")
    for sha in {git("rev-parse", "HEAD"), rev}:
        git("merge-base", "--is-ancestor", idx["code_sha"], sha)
        git(
            "diff",
            "--exit-code",
            idx["code_sha"],
            sha,
            "--",
            "specsim",
            "tests",
            "experiments",
            "requirements.lock",
            "pyproject.toml",
            *[f":!experiments/E013/{n}.py" for n in ("report", "holdout", "release")],
        )
    results = (run / "tests.log").read_text().splitlines()
    n = idx["tests"]["passed"]
    assert (
        results[-1].startswith(f"{n} passed in ") and sum(s.startswith("PASSED ") for s in results) == n
    )
    return rev


def check_raw(run, rev):
    count = 0
    for name, ledger, n in (
        ("matrix", DATA.parent / "E012/published/ledger.json", 24),
        ("pre", DATA / "pre/ledgers.json", 13),
        ("priced", DATA / "priced/ledgers.json", 4),
    ):
        records = json.loads(ledger.read_bytes())
        assert len(records) == n
        for key, record in records.items():
            raw = run / name / key / "raw"
            meta = json.loads((raw / "manifest.json").read_bytes())
            assert meta["code_sha"] == rev and meta["dirty"] is False
            assert meta["pythonhashseed"] == run.name
            assert meta["input_sha256"] == record["input_sha256"] == digest(raw.parent / "input.json")
            assert meta["sha256"] == record["sha256"] and len(meta["sha256"]) == 28
            for filename, h in meta["sha256"].items():
                assert digest(raw / filename) == h, (name, key, filename)
                count += 1
            if name != "matrix":
                replay = run / "replay" / f"{name}-{key}"
                files = list(replay.glob("*.csv"))
                assert len(files) == 19
                for item in files:
                    assert digest(item) == meta["sha256"][item.name]
    assert count == 1148
    for folder in ("offline", "pre", "priced"):
        for f in (DATA / folder).iterdir():
            if f.is_file() and not f.name.startswith("."):
                assert f.read_bytes() == (run / folder / f.name).read_bytes(), f


def check_tables():
    cmd = [sys.executable, "-S", "-m", "experiments.E013.report", str(DATA)]
    assert subprocess.check_output(cmd) == Path("reports/E013-tables.md").read_bytes()
    assert subprocess.check_output(cmd + ["components"]) == gzip.decompress(
        (DATA / "d-components.json.gz").read_bytes()
    )
    # The counterfactual itself uses the installed simulation dependencies.
    assert (
        subprocess.check_output([sys.executable, "-m", "experiments.E013.holdout"])
        == (DATA / "d-holdout.txt").read_bytes()
    )


if __name__ == "__main__":
    run = Path(sys.argv[1])
    rev = check_index(run)
    check_raw(run, rev)
    check_tables()
    print(run.name, rev, "index, 1148 files, 323 replay tables, report and 704 interventions verified")
