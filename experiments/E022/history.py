"""Check exact old test identities and the old release digests, not just their counts."""

from hashlib import sha256
from pathlib import Path
import sys
from .compat import baseline
from .format import ROOT, sha, require
from .audit import at


def check(path):
    baseline()
    for stage, rev in [
        ("E019", "157d687e249eed2493bf6a8efb239a1dab10ab56"),
        ("E020", "6b8832a2b476ffe6a00eeae5cf50d608e88bec5b"),
    ]:
        from .format import decode

        p = Path("results") / stage / "delivery.json"
        require(at(rev, p) == p.read_bytes(), str(p))
        receipt = decode(p.read_bytes())["sha256"]
        for name, h in receipt.items():
            require(sha256(at(rev, name)).hexdigest() == h, name)
            if name.startswith(("results/", "tests/")):
                require(sha(Path(name)) == h, name)
        print(stage, "original", len(receipt))
    nodes = [l[7:] for l in Path(path).read_text().splitlines() if l.startswith("PASSED ")]
    old = sorted(n for n in nodes if not n.startswith("tests/test_e022_"))
    require(len(nodes) == len(set(nodes)) and len(old) == 3844, "test count")
    record = str(len(old)) + " " + sha256(("\n".join(old) + "\n").encode()).hexdigest()
    require(record == (ROOT / "base-ids.txt").read_text().strip(), "historical nodes")
    expected = sorted(
        line[7:]
        for file in ROOT.glob("*-after.txt")
        for line in file.read_text().splitlines()
        if line.startswith("PASSED ")
    )
    require(sorted(set(nodes) - set(old)) == expected, "new nodes")
    print("historical", record, "additional", len(expected))


if __name__ == "__main__":
    check(sys.argv[1])
