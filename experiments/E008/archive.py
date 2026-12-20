"""Produce a portable, lossless audit archive. Compression is outside the business digest."""

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path

GROUPS = ("cases", "budgets", "edges", "mixed", "zero")
VOLATILE = ("python", "dependencies", "code_sha", "dirty", "pythonhashseed", "simulation_wall_ns")


def transfer(src, dst, expand):
    dst.mkdir(parents=True, exist_ok=False)
    for name in GROUPS:
        before, after = src / name, dst / name
        after.mkdir()
        meta = json.loads((before / "manifest.json").read_bytes())
        for k in VOLATILE:
            meta.pop(k, None)
        for file, digest in meta["sha256"].items():
            if Path(file).name != file:
                raise ValueError(file)
            if file == "events.jsonl" and expand:
                raw = gzip.decompress((before / "events.jsonl.gz").read_bytes())
            else:
                raw = (before / file).read_bytes()
            if sha256(raw).hexdigest() != digest:
                raise ValueError(f"{name} {file} digest")
            if file == "events.jsonl" and not expand:
                with gzip.GzipFile(str(after / "events.jsonl.gz"), "wb", mtime=0) as f:
                    f.write(raw)
            else:
                (after / file).write_bytes(raw)
        (after / "manifest.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    if not expand:
        (dst / "compatibility.json").write_bytes((src / "compatibility.json").read_bytes())
        with (src / "cases/events.jsonl").open("rb") as records, (dst / "main-events.jsonl").open("xb") as f:
            for line in records:
                trial = json.loads(line)["case_id"]
                if trial.startswith(("n7t11-base-", "n7t12-base-")):
                    f.write(line)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", type=Path)
    parser.add_argument("dst", type=Path)
    parser.add_argument("--expand", action="store_true")
    args = parser.parse_args()
    transfer(args.src, args.dst, args.expand)
