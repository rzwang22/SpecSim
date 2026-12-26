"""Keep historical range assertions pinned and copy objects across devices."""

import subprocess
from pathlib import Path
from experiments.E023.integrity import check

BASE = "7a18fef7e6269128d651f4f094733f217de07449"
TREE = "5c65151a292b31fca9131898a24a80a21075a43d"


def clone(src, dst, revision):
    subprocess.run(
        ["git", "clone", "-q", "--local", "--no-hardlinks", "--no-checkout", src, dst], check=True
    )
    subprocess.run(["git", "switch", "-q", "--detach", revision], cwd=dst, check=True)
    check(
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=dst, text=True).strip() == revision,
        "checkout",
    )


def scope(cwd="."):
    changes = subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            BASE,
            "--",
            ".",
            ":!conftest.py",
            ":!experiments/E025",
            ":!results/E025",
            ":!tests/test_e025_*.py",
            ":!docs/tasks/SpecSim-E025.md",
            ":!docs/design/E025*.md",
            ":!reports/E025.md",
        ],
        cwd=cwd,
        text=True,
    )
    check(not changes, "history: " + changes)
