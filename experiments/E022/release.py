"""Reconstruct, compare, and check against raw inputs without model dependencies."""

from contextlib import redirect_stdout
from hashlib import sha256
import sys, subprocess
from pathlib import Path
from .format import BASE, ROOT, HERE, same, canon, sha, require, decode
from .audit import at, CAPTURE, TREE, RECEIPT
from .post import status
from .finite import write
from .schedule import small
from .matrix import matrix
from .views import tables


def identity():
    require(
        subprocess.check_output(["git", "rev-parse", BASE + "^{tree}"], text=True).strip()
        == "4a85d73d70f717e18f1b2f7f253487480ac9665f",
        "base",
    )
    for rev in (BASE, CAPTURE, RECEIPT):
        subprocess.run(["git", "merge-base", "--is-ancestor", rev, "HEAD"], check=True)
    require(
        subprocess.check_output(["git", "rev-parse", CAPTURE + "^{tree}"], text=True).strip() == TREE,
        "freeze",
    )
    subprocess.run(
        [
            "git",
            "diff",
            "--exit-code",
            BASE,
            "HEAD",
            "--",
            ".",
            ":!results/E022",
            ":!tests/test_e022_*.py",
            ":!experiments/E022",
            ":!docs/tasks/SpecSim-E022.md",
            ":!docs/design/E022*.md",
            ":!reports/E022.md",
            ":!README.md",
        ],
        check=True,
    )
    for f in ("registration.json", "plan.json"):
        p = HERE / f
        old = at(CAPTURE, p)
        require(p.read_bytes() == old, "frozen " + f)
        data = decode(old)
        for key, h in data.get("sha256", data.get("freeze")).items():
            require(sha(Path(key)) == h == sha256(at(CAPTURE, key)).hexdigest(), key)
    print("baseline and preregistration", BASE, CAPTURE, TREE, flush=True)


def products(out):
    files = {str(p.relative_to(out)): sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    return dict(files=len(files), collection=sha256(canon(files)).hexdigest(), sha256=files)


def release(out):
    identity()
    out.mkdir()
    small(out / "order.tsv")
    with (out / "anchors.txt").open("x") as f, redirect_stdout(f):
        write(out)
    matrix(out)
    subprocess.run([sys.executable, "-S", "-m", "experiments.E022.independent", str(out)], check=True)
    z = status(ROOT / "cpu", out / "post", True)
    require(z["status"] == "complete", str(z)[:300])
    subprocess.run(
        [sys.executable, "-S", "-m", "experiments.E022.audit", str(ROOT / "cpu"), str(out / "post")],
        check=True,
    )
    tables(out)
    data = products(out)
    for k, h in data["sha256"].items():
        if k.startswith("raw/") or k in ("post/mirror.gz", "post/work.gz"):
            continue
        p = ROOT / k.removeprefix("post/")
        require(sha(p) == h, k)
    samples = list((ROOT / "events").glob("*.gz"))
    require(len(samples) == 5, "samples")
    for p in samples:
        same(data["sha256"]["raw/" + p.name], sha(p), p.name)
    same(data, decode((ROOT / "business.json").read_bytes()), "stable outputs")
    print("stable", data["files"], data["collection"], flush=True)


if __name__ == "__main__":
    release(Path(sys.argv[1]))
