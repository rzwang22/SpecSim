"""Optional public excerpts. Only read objects from a single Git commit."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]


def bundle(required, pairs):
    files = required.copy()

    def build():
        manifest = "".join(f"{sha256(files[k]).hexdigest()}  {k}\n" for k in sorted(files))
        raw = BytesIO()
        with ZipFile(raw, "w") as z:
            for path, data in sorted({**files, "SHA256SUMS": manifest.encode()}.items()):
                z.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)
        return raw.getvalue()

    for group in pairs:
        files.update(group)
        if len(build()) > 256 * 1024:
            for k in group:
                del files[k]
    data = build()
    if len(data) > 512 * 1024:
        raise ValueError("required content exceeds Lite hard limit")
    return data


def main(out):
    if out.suffix != ".zip" or out.is_relative_to(ROOT):
        raise ValueError("choose a new .zip outside this worktree")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    rev = git("rev-parse", "HEAD").decode().strip()
    base = "https://github.com/rzwang22/SpecSim"
    link = f"{base}/blob/{rev}"
    index = git("show", f"{rev}:results/E011/index.json")
    info = json.loads(index)

    def read(name):
        path = "results/E011/published/" + name
        data = git("show", f"{rev}:{path}")
        if sha256(data).hexdigest() != info["files"][path]["sha256"]:
            raise ValueError(path)
        return data

    notes = f"""SpecSim E011 synthetic     exp/e011
{rev}
{link}/reports/E011.md
{link}/results/E011/index.json
{base}/compare/{info['base']}...{rev}

shasum -a 256 -c SHA256SUMS
git clone --branch exp/e011 {base}.git
cd SpecSim
git switch --detach {rev}
bash experiments/E011/reproduce.sh current

Use the current command to rebuild all trials, including omitted examples.
Requires Git, uv and Bash. No historical archive or local input needed.
"""
    files = {"README.txt": notes.encode(), "index.json": index, "interaction.csv": read("interaction.csv")}
    pairs = [
        {name: read("examples/" + name) for name in (case + ".events.jsonl", case + ".registrations.jsonl")}
        for case in ("shift", "wrong")
    ]
    content = bundle(files, pairs)
    with out.open("xb") as f:
        f.write(content)
    print(rev, len(content), "bytes", sha256(content).hexdigest())


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
