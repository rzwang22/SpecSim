"""Exact old and new test identities plus immutable Git scope."""

from pathlib import Path
from hashlib import sha256
import sys
from .integrity import ROOT, same, check
from .audit import verify_objects


def validate(p):
    verify_objects()
    nodes = [line[7:] for line in p.read_text().splitlines() if line.startswith("PASSED ")]
    base = sorted(k for k in nodes if not k.startswith("tests/test_e023_"))
    sha = sha256(("\n".join(base) + "\n").encode()).hexdigest()
    check(len(base) == 4080 and len(nodes) == len(set(nodes)), "id count")
    same(f"{len(base)} {sha}", (ROOT / "base-ids.txt").read_text().strip(), "old ids")
    after = sorted(
        x[7:]
        for p in ROOT.glob("*-after.txt")
        for x in p.read_text().splitlines()
        if x.startswith("PASSED ")
    )
    same(sorted(set(nodes) - set(base)), after, "regressions")
    print("old nodes", len(base), sha, "new", len(after))


if __name__ == "__main__":
    validate(Path(sys.argv[1]))
