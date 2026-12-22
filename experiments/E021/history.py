"""Verify old receipts at their original commits and frozen inputs at HEAD."""

from hashlib import sha256
from pathlib import Path
import json, subprocess, sys

BASE = "6b8832a2b476ffe6a00eeae5cf50d608e88bec5b"
PRE = "6ebe4f9da91bb4140e06670b04a4a9d013527609"
TREE = "229b768dcffb9843036212ea25759bb150d5a5fa"


def git(*args):
    return subprocess.check_output(["git", *args])


def historical():
    if git("rev-parse", BASE + "^{tree}").decode().strip() != TREE:
        raise ValueError("base")
    git(
        "diff",
        "--exit-code",
        BASE,
        "HEAD",
        "--",
        "requirements.lock",
        "tests",
        ":!tests/test_e021_*.py",
        "results",
        ":!results/E021",
        "specsim/engine.py",
        "experiments/E020/plan.json",
        "experiments/E020/analysis.py",
        "experiments/E020/wall.py",
    )
    if (
        git("show", PRE + ":results/E020/forecast.tsv")
        != Path("results/E020/forecast.tsv").read_bytes()
    ):
        raise ValueError("forecast")
    for k, rev in (("E019", "157d687e249eed2493bf6a8efb239a1dab10ab56"), ("E020", BASE)):
        path = f"results/{k}/delivery.json"
        original = git("show", rev + ":" + path)
        if Path(path).read_bytes() != original:
            raise ValueError(path)
        h = json.loads(original)["sha256"]
        for name, value in h.items():
            if sha256(git("show", rev + ":" + name)).hexdigest() != value:
                raise ValueError(name)
            if (
                name.startswith(("results/", "tests/"))
                and sha256(Path(name).read_bytes()).hexdigest() != value
            ):
                raise ValueError(name)
        print(k, "original receipt", len(h))


def ids(file):
    nodes = [l[7:] for l in Path(file).read_text().splitlines() if l.startswith("PASSED ")]
    if not nodes or len(nodes) != len(set(nodes)):
        raise ValueError("test IDs")
    base = [n for n in nodes if not n.startswith("tests/test_e021_")]
    txt = str(len(base)) + " " + sha256(("\n".join(sorted(base)) + "\n").encode()).hexdigest()
    if txt != Path("results/E021/base-ids.txt").read_text().strip():
        raise ValueError("historical IDs")
    new = sorted("PASSED " + s for s in nodes if s not in set(base))
    expected = sorted(
        row
        for f in Path("results/E021").glob("*-after.txt")
        for row in f.read_text().splitlines()
        if row.startswith("PASSED ")
    )
    if new != expected:
        raise ValueError("new IDs")
    print("base", txt, "additional", len(new))


if __name__ == "__main__":
    historical()
    if len(sys.argv) > 1:
        ids(sys.argv[1])
