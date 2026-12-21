"""Check frozen source indexes at their own revisions, rebuilt outputs at today's code."""

import json, sys, subprocess
from pathlib import Path
from hashlib import sha256

BASE = "0687daee814ada199672927965d6434a7d6d0a3d"


def history(matrix):
    from experiments.E012.verify import people

    def at(rev, file):
        return subprocess.check_output(["git", "show", rev + ":" + str(file)])

    for ver, rev, n in [("E012", BASE, 81), ("E011", "b2ad89c99631b6d3f7011756747565019f367eb3", 90)]:
        files = json.loads(at(rev, f"results/{ver}/index.json"))["files"]
        assert len(files) == n
        for key, meta in files.items():
            assert sha256(at(rev, key)).hexdigest() == meta["sha256"], key
        print(ver, n, "Git objects verified")
    folder = Path("results/E012/published")
    ledger = json.loads((folder / "ledger.json").read_bytes())
    assert len(ledger) == 24
    for key, rec in ledger.items():
        raw = matrix / key / "raw"
        assert sha256((raw.parent / "input.json").read_bytes()).hexdigest() == rec["input_sha256"]
        m = json.loads((raw / "manifest.json").read_bytes())
        assert {k: m[k] for k in rec} == rec
        assert len(rec["sha256"]) == 28
        for n, sha in rec["sha256"].items():
            assert sha256((raw / n).read_bytes()).hexdigest() == sha, (key, n)
    people(matrix, folder)
    print("24 inputs, 672 stable files, 1024 deliveries groups verified")


if __name__ == "__main__":
    history(Path(sys.argv[1]))
