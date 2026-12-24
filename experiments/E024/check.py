"""Inventory and frozen Git scope. No model imports."""

from hashlib import sha256
from pathlib import Path
import sys
from experiments.E023.integrity import check, digest, exact, sha, decode, same, one
from .strict import BASE, BASE_TREE, git, files
from .protocol import ROOT, bind, FILE

RECEIPT = ROOT / "delivery.json"
ACQ = "results/E024/acquisition.json"


def collected():
    (commit,) = git("log", "--diff-filter=A", "--format=%H", "HEAD", "--", ACQ).decode().split()
    freeze = git("rev-parse", commit + "^").decode().strip()
    return freeze, git("rev-parse", freeze + "^{tree}").decode().strip(), commit


def manifest(d):
    hashes = files(d)
    return dict(files=len(hashes), collection=digest(hashes), sha256=hashes)


def build(staging=False):
    names = (
        git("diff", "--name-only", *(["--cached", BASE] if staging else [BASE, "HEAD"]))
        .decode()
        .splitlines()
    )
    freeze, tree, capture = collected()
    paths = {k: sha(Path(k)) for k in names if k != str(RECEIPT)}
    return dict(
        base=BASE,
        base_tree=BASE_TREE,
        freeze=freeze,
        tree=tree,
        capture=capture,
        code=(ROOT / "repeat.txt").read_text().splitlines()[0].split()[-1],
        sha256=paths,
        files=len(paths),
        collection=digest(paths),
    )


def inspect():
    freeze, tree, commit = collected()
    idx = decode(Path(ACQ).read_bytes())
    same(
        sorted(git("diff", "--name-only", freeze, commit).decode().splitlines()),
        sorted([ACQ] + ["results/E024/cpu/" + k for k in idx["sha256"]]),
        "raw delta",
    )
    check(not git("diff", "--name-only", commit, "HEAD", "--", ACQ, ROOT / "cpu"), "raw drift")
    bind(ROOT / "cpu", True)
    check(
        not git(
            "diff",
            "--name-only",
            BASE,
            "HEAD",
            "--",
            ".",
            ":!conftest.py",
            ":!results/E024",
            ":!experiments/E024",
            ":!tests/test_e024_*.py",
            ":!docs/tasks/SpecSim-E024.md",
            ":!docs/design/E024*.md",
            ":!reports/E024.md",
        ),
        "scope",
    )
    if RECEIPT.exists():
        d = build()
        same(d, decode(RECEIPT.read_bytes()), "coverage")
        print("delivery", d["files"], d["collection"])
    if (ROOT / "business.json").exists():
        h = decode((ROOT / "business.json").read_bytes())
        same([len(h["sha256"]), digest(h["sha256"])], [h["files"], h["collection"]], "products")
        for k, t in h["sha256"].items():
            p = ROOT / k.split("/", 1)[-1]
            if p.is_file():
                check(sha(p) == t, k)
        print("business", h["files"], h["collection"])
    print("freeze", freeze, tree, "raw", commit, len(idx["sha256"]))


def ids(path):
    nodes = sorted(x[7:] for x in path.read_text().splitlines() if x.startswith("PASSED "))
    check(len(nodes) == len(set(nodes)), "duplicate test")
    old = [n for n in nodes if not n.startswith("tests/test_e024_")]
    label = str(len(old)) + " " + sha256(("\n".join(old) + "\n").encode()).hexdigest()
    same(label, (ROOT / "base-ids.txt").read_text().strip(), "old test IDs")
    new = sorted(
        k[7:]
        for f in ROOT.glob("*-after.txt")
        for k in f.read_text().splitlines()
        if k.startswith("PASSED ")
    )
    same(sorted(set(nodes) - set(old)), new, "new IDs")
    print("old", label, "added", len(new), "total", len(nodes))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        ids(Path(sys.argv[1]))
    else:
        inspect()
