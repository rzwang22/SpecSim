"""Unmodified E021 files, strict adapter for untrusted repeats and pinned archives."""

from pathlib import Path
from hashlib import sha256
import subprocess, sys
from .format import BASE, decode, same, require, sha


def pinned(rel):
    return subprocess.check_output(["git", "show", BASE + ":" + str(rel)])


def assess(folder, formal=False):
    from . import reader, oracle

    try:
        if formal:
            trusted = decode(pinned("results/E021/acquisition.json"))
            same(
                {str(p.relative_to(folder)): sha(p) for p in folder.glob("*/*")},
                trusted["sha256"],
                "E021 manifest",
            )
        path = Path("experiments/E021/plan.json")
        data = pinned(path)
        require(path.read_bytes() == data, "E021 plan")
        seq = decode(data)["sessions"]
        both = [m.sessions(folder, seq, sha(path), True) for m in (reader, oracle)]
        qty = 0
        issues = []
        for (z, r), (other, refs) in zip(*both, strict=True):
            same(z["seed"], other["seed"], "seed")
            for a, b in zip(r, refs, strict=True):
                same(a["keys"], b["keys"], "physical")
                for k, v in b["cost"].items():
                    same(v, a["cost"][k], k)
                qty += 1
                issues.extend(t for t in b["bad"] if t[0] in ("visited", "output"))
        return dict(
            status="incomparable" if issues else "comparable", runs=qty, first=next(iter(issues), None)
        )
    except Exception as e:
        return dict(status="invalid", reason=str(e))


def baseline():
    d = decode(pinned("results/E021/delivery.json"))
    require(len(d["sha256"]) == d["files"] == 103, "receipt")
    for f, h in d["sha256"].items():
        require(sha256(pinned(f)).hexdigest() == h and sha(Path(f)) == h, f)
    print("E021 receipt", d["files"])
    for stage, idx, n in (
        ("E019", "index.json", 2030),
        ("E020", "business.json", 1927),
        ("E021", "business.json", 41),
    ):
        p = Path("results") / stage / idx
        r = decode(pinned(p))
        require(p.read_bytes() == pinned(p) and r["files"] == n, stage)
        print(stage, n, r["collection"])


if __name__ == "__main__":
    baseline()
    x = assess(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results/E021/cpu"), len(sys.argv) == 1)
    print(x)
    if x["status"] != "comparable":
        raise SystemExit(2)
