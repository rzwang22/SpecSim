"""Bind a fresh, checked run to the published version and historical evidence."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from report import build

HERE = Path("results/E011")
PUBLIC = HERE / "published"


def must(ok, what):
    if not ok:
        raise ValueError(what)


def verify(where):
    info = json.loads((HERE / "index.json").read_bytes())
    subprocess.run(["git", "merge-base", "--is-ancestor", info["code_sha"], "HEAD"], check=True)
    subprocess.run(["git", "diff", "--exit-code", info["code_sha"], "HEAD", "--", "specsim", "tests",
                    "experiments", ":!experiments/E011/report.py", ":!experiments/E011/verify.py",
                    "pyproject.toml", "requirements.lock"], check=True)
    for key, wanted in info["files"].items():
        path = Path(key)
        content = path.read_bytes()
        must(len(content) == wanted["bytes"] and sha256(content).hexdigest() == wanted["sha256"], key)
    run = json.loads((where / "raw/manifest.json").read_bytes())
    stable = json.loads((PUBLIC / "manifest.json").read_bytes())
    for key, val in stable.items():
        must(run[key] == val, key)
    must(info["counts"] == stable["counts"] and info["events"] == stable["events"]
         and info["registrations"] == stable["registrations"], "index totals")
    for key, digest in stable["sha256"].items():
        must(sha256((where / "raw" / key).read_bytes()).hexdigest() == digest, key)
    for name in ("python", "dependencies"):
        must(info[name] == run[name], name)
    seed = run["pythonhashseed"]
    record = info["verification"][seed]
    must(record["tests"] == (where / "tests.log").read_text().splitlines()[-1].split(" in ")[0],
         "test summary")
    width = json.loads((where / "width.json").read_bytes())
    for k in ("width", "k", "states"):
        must(width[k] == record["wide"][k], "wide " + k)
    def contents(path):
        return {p.relative_to(path): p.read_bytes() for p in path.rglob("*") if p.is_file()}
    must(contents(where / "published") == contents(PUBLIC), "published")
    tables = "\n".join(build(where / "published")) + "\n"
    must(tables == Path("reports/E011-tables.md").read_text(), "report tables")
    print(f"Verified {seed}, {len(stable['sha256'])} raw files and {len(info['files'])} indexed files")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
