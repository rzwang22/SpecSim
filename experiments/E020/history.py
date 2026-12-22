"""Audit original files from Git, never substitute current code in an old receipt."""

from pathlib import Path
import subprocess, json, hashlib

BASE = "157d687e249eed2493bf6a8efb239a1dab10ab56"


def blob(name):
    return subprocess.check_output(["git", "show", BASE + ":" + name])


def verify():
    manifest = json.loads(blob("results/E019/delivery.json"))
    assert len(manifest["sha256"]) == 101
    diff = []
    for file, sha in manifest["sha256"].items():
        assert hashlib.sha256(blob(file)).hexdigest() == sha, file
        if hashlib.sha256(Path(file).read_bytes()).hexdigest() != sha:
            assert not file.startswith(("results/", "tests/")), file
            diff.append(file)
    print("E019 original receipt", len(manifest["sha256"]), "current differences", diff)


if __name__ == "__main__":
    verify()
