"""Check red commits by exact pytest node IDs in single-use ephemeral directories."""

from pathlib import Path
import subprocess, sys, tempfile

ROOT = Path("results/E020")


def run(stage, sha):
    subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], check=True)
    with tempfile.TemporaryDirectory() as target:
        with subprocess.Popen(
            ["git", "archive", sha, "specsim", "experiments", "docs/tasks", "results", "tests"],
            stdout=subprocess.PIPE,
        ) as proc:
            subprocess.run(["tar", "xf", "-", "-C", target], stdin=proc.stdout, check=True)
            if proc.wait():
                raise ValueError("archive")
        p = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-W",
                "error",
                "-rA",
                "--tb=no",
                f"tests/test_e020_{stage}.py",
            ],
            cwd=target,
            stdout=subprocess.PIPE,
            text=True,
        )
        items = [
            x.split(" - ")[0]
            for x in p.stdout.splitlines()
            if x.startswith(("FAILED ", "PASSED ", "ERROR "))
        ]
        if p.returncode != 1 or items != (ROOT / f"{stage}-before.txt").read_text().splitlines():
            raise ValueError((stage, p.stdout[-500:]))
        print(stage, sha, p.stdout.splitlines()[-1], flush=True)


if __name__ == "__main__":
    for entry in (ROOT / "red-commits.txt").read_text().splitlines():
        run(*entry.split())
