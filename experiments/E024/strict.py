"""Versioned E023 gates. No trust in a manifest presented by the submitter."""

from pathlib import Path
from copy import deepcopy
from hashlib import sha256
from itertools import zip_longest
import stat
from experiments.E023.integrity import ROOT, HERE, Fault, exact, one, sha, decode, check, same
from experiments.E023.audit import PRE, TREE, COLLECTION, git

BASE = "ccb7653443f1bec64a55a22a9a02bfcaa3e87db7"
BASE_TREE = "4cd336ab822c3394faa131370e5bdf5b811e99c2"


def files(root):
    root = Path(root)
    check(
        ".." not in root.parts and all(not p.is_symlink() for p in [root, *root.parents]), "unsafe path"
    )
    check(root.is_dir(), "root")
    result = {}

    def descend(folder):
        entries = sorted(folder.iterdir())
        check(entries, "empty directory")
        for p in entries:
            meta = p.lstat()
            if stat.S_ISDIR(meta.st_mode):
                descend(p)
            else:
                check(stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1, p.name)
                result[p.relative_to(root).as_posix()] = sha(p)

    descend(root)
    return result


def verify_code(rev, tree, plan):
    check(git("rev-parse", rev + "^{tree}").decode().strip() == tree, "git tree")
    blob = git("show", rev + ":" + str(plan))
    check(blob == plan.read_bytes(), "plan")
    for name, h in decode(blob)["freeze"].items():
        check(sha(Path(name)) == h == sha256(git("show", rev + ":" + name)).hexdigest(), name)
    return sha256(blob).hexdigest()


def historical(folder):
    check(git("rev-parse", BASE + "^{tree}").decode().strip() == BASE_TREE, "base")
    idx = decode(git("show", COLLECTION + ":results/E023/acquisition.json"))
    same(dict(revision=PRE, tree=TREE, sha256=files(folder)), idx, "submitted CPU inventory")
    h = verify_code(PRE, TREE, HERE / "plan.json")
    for s in range(1, 9):
        launch = one(folder / f"s{s}/launch.gz")
        same([launch[k] for k in ("session", "revision", "tree", "plan")], [s, PRE, TREE, h], "launch")
    return idx


def compare_rows(path, want, typ=list):
    end = object()
    for i, (a, b) in enumerate(zip_longest(exact(path, typ=typ), want, fillvalue=end), 1):
        try:
            check(a is not end, "missing row")
            check(b is not end, "unexpected row")
            same(a, b, path.name)
        except ValueError as e:
            raise Fault(path, i, e) from e


def verdict(rows):
    """Finite iterables only. legacy.verdict is internal here and receives a tuple of snapshots."""
    from experiments.E023 import legacy

    return legacy.verdict(tuple(deepcopy(row) for row in rows))


def audit23(folder, measured):
    from experiments.E023.audit import audit

    historical(folder)
    # Exact sealed bytes (including all idle vectors), then the independent input reconstruction.
    audit(folder, measured, False)
    index = decode(git("show", BASE + ":results/E023/business.json"))
    same(
        {"measured/" + k: v for k, v in files(measured).items()},
        {k: v for k, v in index["sha256"].items() if k.startswith("measured/")},
        "derived bytes",
    )
    print("bound CPU and derived", index["files"], index["collection"])


if __name__ == "__main__":
    import sys

    audit23(Path(sys.argv[1]), Path(sys.argv[2]))
