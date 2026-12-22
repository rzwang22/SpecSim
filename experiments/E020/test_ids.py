"""Exact pytest identities. Old IDs are pinned before starting the new experiment."""

from hashlib import sha256
from pathlib import Path
import sys


def key(path):
    ids = [x.removeprefix("PASSED ") for x in path.read_text().splitlines() if x.startswith("PASSED ")]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("test coverage")
    return ids


def summary(items):
    return str(len(items)) + " " + sha256(("\n".join(sorted(items)) + "\n").encode()).hexdigest()


if __name__ == "__main__":
    data = Path("results/E020")
    ids = key(Path(sys.argv[1]))
    prev = [i for i in ids if not i.startswith("tests/test_e020_")]
    print("base IDs", summary(prev))
    if summary(prev) != (data / "base-ids.txt").read_text().strip():
        raise ValueError("changed IDs")
    if sys.argv[2] == "all":
        now = sorted(i for i in ids if i not in set(prev))
        expected = sorted(i for p in data.glob("*-after.txt") for i in key(p))
        if expected != now:
            raise ValueError("new test domain")
        print("additional IDs", summary(now))
