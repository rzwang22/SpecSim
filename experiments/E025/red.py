"""Replay the pre-implementation test IDs in isolated, non-shallow checkouts."""

from tempfile import TemporaryDirectory
from pathlib import Path
import sys, subprocess
from experiments.E023.integrity import check as require

ROOT = Path("results/E025")


def run(stage, sha, *cases):
    subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], check=True)
    with TemporaryDirectory() as folder:
        subprocess.run(
            ["git", "clone", "-q", "--no-checkout", "--local", "--no-hardlinks", ".", folder],
            check=True,
        )
        subprocess.run(["git", "switch", "-q", "--detach", sha], cwd=folder, check=True)
        p = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-W",
                "error",
                "-q",
                "-rA",
                "--tb=no",
                *(f"tests/test_e025_{key}.py" for key in cases),
            ],
            cwd=folder,
            text=True,
            stdout=subprocess.PIPE,
        )
        ids = [
            x.split(" - ")[0]
            for x in p.stdout.splitlines()
            if x.startswith(("FAILED ", "PASSED ", "ERROR "))
        ]
        require(
            p.returncode == 1 and ids == (ROOT / f"{stage}-before.txt").read_text().splitlines(),
            (stage, p.stdout[-500:]),
        )
        print(stage, sha, p.stdout.splitlines()[-1], flush=True)


if __name__ == "__main__":
    for row in (ROOT / "red.txt").read_text().splitlines():
        run(*row.split())
