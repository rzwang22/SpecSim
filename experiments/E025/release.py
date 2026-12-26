"""Read-only Git identity checks and deterministic regeneration. No model imports."""

import subprocess, sys, shutil
from pathlib import Path
from hashlib import sha256
from experiments.E023.integrity import same, decode, check, digest, sha, exact
from experiments.E024.strict import files, git
from .checkout import BASE, TREE, scope
from .origin import ROOT, PLAN, SEAL, bind, collected, schedule

RECEIPT = ROOT / "delivery.json"
CPU = ROOT / "cpu"


def ids(path):
    passed = sorted(x[7:] for x in path.read_text().splitlines() if x.startswith("PASSED "))
    check(len(passed) == len(set(passed)), "duplicate node")
    old = [n for n in passed if not n.startswith("tests/test_e025_")]
    expected = sorted(
        n[7:]
        for p in ROOT.glob("*-after.txt")
        for n in p.read_text().splitlines()
        if n.startswith("PASSED ")
    )
    label = str(len(old)) + " " + sha256(("\n".join(old) + "\n").encode()).hexdigest()
    same(label, (ROOT / "base-ids.txt").read_text().strip(), "base IDs")
    same(sorted(set(passed) - set(old)), expected, "added IDs")
    print("old", label, "added", len(expected), "total", len(passed))


def manifest(out):
    x = files(out)
    return dict(files=len(x), collection=digest(x), sha256=x)


def delivery(stage=False):
    delta = (
        git("diff", "--name-only", *(["--cached", BASE] if stage else [BASE, "HEAD"]))
        .decode()
        .splitlines()
    )
    lookup = {k: sha(Path(k)) for k in delta if k != str(RECEIPT)}
    idx = decode(SEAL.read_bytes())
    return dict(
        base=BASE,
        base_tree=TREE,
        freeze=idx["revision"],
        tree=idx["tree"],
        capture=collected(),
        code=(ROOT / "repeat.txt").read_text().splitlines()[0].split()[-1],
        files=len(lookup),
        collection=digest(lookup),
        sha256=lookup,
    )


def inspect():
    scope()
    same(git("rev-parse", BASE + "^{tree}").decode().strip(), TREE, "baseline")
    raw = collected()
    idx = decode(SEAL.read_bytes())
    pre = idx["revision"]
    same(
        sorted(git("diff", "--name-only", pre, raw).decode().splitlines()),
        sorted([str(SEAL)] + [str(CPU / k) for k in idx["sha256"]]),
        "capture-only",
    )
    check(not git("diff", "--name-only", raw, "HEAD", "--", CPU, SEAL, PLAN), "frozen history")
    same(decode(git("show", raw + ":" + str(SEAL))), idx, "collection index")
    bind(CPU, True)
    same(schedule(), list(exact(ROOT / "schedule.gz", 660)), "order")
    # Earlier evidence remains pinned by the historical objects, not a user-supplied inventory.
    for k in ("delivery", "business"):
        file = Path("results/E024") / (k + ".json")
        trusted = decode(git("show", BASE + ":" + str(file)))
        same(decode(file.read_bytes()), trusted, str(file))
        same(
            [len(trusted["sha256"]), digest(trusted["sha256"])],
            [trusted["files"], trusted["collection"]],
            k,
        )
        if k == "delivery":
            for path, h in trusted["sha256"].items():
                if path != "conftest.py":
                    same(sha(Path(path)), h, path)
        print("historical", k, trusted["files"], trusted["collection"])
    if RECEIPT.exists():
        expected = delivery()
        same(expected, decode(RECEIPT.read_bytes()), "all changes")
        print("delivery", expected["files"], expected["collection"])
    print("freeze", pre, idx["tree"], "raw", raw)


def verify_tables(cpu, out):
    """Reconstruct from the submitted CPU directory without using submitted totals."""
    from .audit import rebuild

    metrics, rows = rebuild(cpu, "sealed")
    same(decode((out / "metrics.json").read_bytes()), metrics, "metrics")
    for j, (observed, expected) in enumerate(
        zip(exact(out / "pairs.gz", len(rows), list), rows, strict=True)
    ):
        same(observed, expected, ("pairs", j))
    same(
        decode((out / "summary.json").read_bytes()),
        dict(
            status="complete",
            source="sealed",
            primary=metrics["primary"],
            conditional=metrics["conditional"],
            metrics=sha(out / "metrics.json"),
            pairs=sha(out / "pairs.gz"),
            raw=digest(files(cpu)),
        ),
        "receipt",
    )


def full(out):
    from . import engine, post, views
    from experiments.E013.work import save

    inspect()
    out.mkdir(parents=True)
    sim = out / "sim"
    engine.generate(sim)
    subprocess.run([sys.executable, "-S", "-m", "experiments.E025.reference", sim], check=True)
    for p in (ROOT / "events").glob("*.gz"):
        same(sha(p), sha(sim / "raw" / p.name), p.name)
    save(sim / "schedule.gz", schedule())
    target = out / "measured"
    result = post.post(CPU, target, True)
    print("post", result)
    check(result["status"] == "complete", "audit")
    for name in ("paths.gz", "rounds.gz"):
        shutil.copyfile(sim / name, target / name)
    views.save(target)
    for directory in (sim, target):
        for p in directory.iterdir():
            if p.is_file():
                same(sha(p), sha(ROOT / p.name), p.name)
    data = manifest(out)
    if (ROOT / "business.json").exists():
        same(data, decode((ROOT / "business.json").read_bytes()), "regenerated")
    print("regenerated", data["files"], data["collection"])


def case():
    from .engine import example
    from .views import render, validate
    from .cache import Cache

    b = Cache("toy")
    z = b.start("req", 1, "V", [10, 11, 12], [[21], [22]])
    print("keep second", b.commit(z, [22, 31], False), "prefix", b.prefix("req"))
    b.release("req")
    example()
    x = render(ROOT)
    validate(ROOT, x)
    print("worst", x["L"]["worst"], "G_L ns", decode((ROOT / "metrics.json").read_bytes())["primary"])


if __name__ == "__main__":
    if sys.argv[1] == "ids":
        ids(Path(sys.argv[2]))
    elif sys.argv[1] == "case":
        case()
    elif sys.argv[1] == "inspect":
        inspect()
    else:
        full(Path(sys.argv[1]))
