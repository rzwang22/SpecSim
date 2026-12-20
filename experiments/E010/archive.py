"""Reversible, deterministic compression of each business file. Exclude machine metadata."""

import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

CLEAR = {"runs.csv", "comparisons.csv", "fixed.csv", "slo.csv", "effective.json"}
META = ("code_sha", "dirty", "python", "dependencies", "pythonhashseed", "simulation_wall_ns")


def transfer(src, dest, expand):
    dest.mkdir()
    manifest = json.loads((src / "manifest.json").read_bytes())
    for col in META:
        manifest.pop(col, None)
    for name, digest in manifest["sha256"].items():
        if not name or name != Path(name).name or name in (".", ".."):
            raise ValueError(name)
        zipped = name not in CLEAR
        if expand and zipped:
            payload = gzip.decompress((src / (name + ".gz")).read_bytes())
        else:
            payload = (src / name).read_bytes()
        if sha256(payload).hexdigest() != digest:
            raise ValueError(name)
        if zipped and not expand:
            with (
                (dest / (name + ".gz")).open("xb") as f,
                gzip.GzipFile(filename="", fileobj=f, mode="wb", compresslevel=6, mtime=0) as out,
            ):
                out.write(payload)
        else:
            (dest / name).write_bytes(payload)
    (dest / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    transfer(Path(sys.argv[1]), Path(sys.argv[2]), "--expand" in sys.argv[3:])
