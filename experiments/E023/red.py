"""Replay the pre-implementation test IDs in isolated, non-shallow checkouts."""

from tempfile import TemporaryDirectory
from pathlib import Path
import sys, subprocess
from .integrity import ROOT, check as require


def run(stage, sha):
    subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], check=True)
    with TemporaryDirectory() as folder:
        subprocess.run(["git", "clone", "-q", "--no-checkout", "--local", ".", folder], check=True)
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
                f"tests/test_e023_{stage}.py",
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
    for row in ((ROOT / "red.txt").read_text() + (ROOT / "red2.txt").read_text()).splitlines():
        run(*row.split())
    sha = "1d241603c7b7173fd14059ad590ce34c500b7bc3"
    with TemporaryDirectory() as folder:
        subprocess.run(["git", "clone", "--local", "--no-checkout", "-q", ".", folder], check=True)
        subprocess.run(["git", "switch", "--detach", "-q", sha], cwd=folder, check=True)
        result = subprocess.run(
            [sys.executable, "-W", "error", "-m", "experiments.E023.check_stream"],
            cwd=folder,
            capture_output=True,
            text=True,
        )
        proof = result.stdout + result.stderr.splitlines()[-1] + "\n"
        require(
            result.returncode == 1 and proof == (ROOT / "one-shot-before.txt").read_text(),
            "stream evidence",
        )
        print("one-shot", sha, result.stdout.strip())
