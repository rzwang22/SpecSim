"""Verify complete public coverage (manifest excludes only itself) and regenerated tables."""

from pathlib import Path
from .integrity import BASE, ROOT, sha, digest, decode, same, check, exact
from .audit import verify_objects, git, PRE, TREE, COLLECTION, estimates, verify_measures
from .views import render

FILE = ROOT / "delivery.json"


def build(staging=False):
    paths = set(
        git("diff", "--cached", "--name-only", BASE).decode().splitlines()
        if staging
        else git("diff", "--name-only", BASE, "HEAD").decode().splitlines()
    )
    paths.discard(str(FILE))
    hashes = {k: sha(Path(k)) for k in sorted(paths)}
    return dict(
        base=BASE,
        freeze=PRE,
        tree=TREE,
        acquisition=COLLECTION,
        deterministic="e454dedcdaf7e0aa2623c3203515ef217004c4d7",
        test_seeds=[51503, 92761],
        python="3.12.13",
        commands=[
            "bash experiments/E023/reproduce.sh " + x for x in ("prepare", "case", "current", "red")
        ],
        files=len(hashes),
        collection=digest(hashes),
        sha256=hashes,
    )


def inspect():
    record = decode(FILE.read_bytes())
    same(build(), record, "public inventory")
    check(not git("diff", "--name-only", "HEAD"), "checkout")
    verify_objects()
    data = decode((ROOT / "business.json").read_bytes())
    check(
        data["files"] == len(data["sha256"]) and data["collection"] == digest(data["sha256"]),
        "business",
    )
    for name, h in data["sha256"].items():
        p = ROOT / Path(name).name
        if p.is_file():
            check(sha(p) == h, name)
    rows = list(exact(ROOT / "prices.gz", 5888))
    result = decode((ROOT / "summary.json").read_bytes())
    verify_measures(result["performance"], estimates(rows))
    render(ROOT)
    print(
        "delivery", record["files"], record["collection"], "stable", data["files"], data["collection"]
    )


if __name__ == "__main__":
    inspect()
