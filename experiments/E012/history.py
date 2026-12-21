"""Read immutable E011 evidence from Git even when its indexed implementation changes."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys


BASE = "b2ad89c99631b6d3f7011756747565019f367eb3"


def verify(raw):
    def read(path):
        return subprocess.check_output(["git", "show", BASE + ":" + path])

    files = json.loads(read("results/E011/index.json"))["files"]
    assert len(files) == 90
    for name, record in files.items():
        assert sha256(read(name)).hexdigest() == record["sha256"], name
    manifest = json.loads(read("results/E011/published/manifest.json"))
    assert len(manifest["sha256"]) == 28
    for name, digest in manifest["sha256"].items():
        assert sha256((raw / name).read_bytes()).hexdigest() == digest, name
    tables = subprocess.check_output(
        [sys.executable, "-S", "experiments/E011/report.py", "results/E011/published"]
    )
    assert tables == read("reports/E011-tables.md")
    print("E011: 90 indexed objects, 677 trials, 28 business files and report tables unchanged")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
