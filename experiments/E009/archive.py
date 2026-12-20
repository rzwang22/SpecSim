"""Portable workload shards with deterministic business bytes and separate run metadata."""

from hashlib import sha256
import gzip
import json
import csv
from pathlib import Path
import sys

GROUPS = ("c1", "c2", "c3", "c4", "c5")
VOLATILE = {"code_sha", "dirty", "python", "pythonhashseed", "dependencies", "simulation_wall_ns"}
READABLE = {"totals.csv", "members.csv", "best.csv", "effective.json"}


def pack(p, raw):
    with (
        p.open("xb") as dest,
        gzip.GzipFile(filename="", mode="wb", fileobj=dest, mtime=0, compresslevel=6) as f,
    ):
        f.write(raw)


def transfer(src, dest, unpack=False):
    dest.mkdir(parents=True)
    for group in GROUPS:
        origin, target = src / group, dest / group
        target.mkdir()
        manifest = json.loads((origin / "manifest.json").read_bytes())
        for field in VOLATILE:
            manifest.pop(field, None)
        for name, digest in manifest["sha256"].items():
            if not name or name != Path(name).name or name in (".", ".."):
                raise ValueError(name)
            if unpack and name not in READABLE:
                raw = gzip.decompress((origin / (name + ".gz")).read_bytes())
            else:
                raw = (origin / name).read_bytes()
            if sha256(raw).hexdigest() != digest:
                raise ValueError(f"{group} {name} checksum")
            if unpack or name in READABLE:
                (target / name).write_bytes(raw)
            else:
                pack(target / (name + ".gz"), raw)
        (target / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    if not unpack:
        directory = src / "proof"
        for f in ("compatibility.jsonl", "privacy.jsonl", "forced.jsonl.gz", "anchors.jsonl"):
            (dest / f).write_bytes((directory / f).read_bytes())
        index = []
        with (dest / "main-events.jsonl").open("xb") as out:
            number = 0
            for g in GROUPS[:-1]:
                with (src / g / "members.csv").open(newline="") as members:
                    by_case = {
                        r["case_id"]
                        for r in csv.DictReader(members)
                        if r["flow"] in ("n7t11", "n7t12", "wave-5-8-12", "tree-ab", "tree-xb", "long")
                        and r["rule"] != "cap"
                        and r["model"] == "base"
                    }
                with (src / g / "events.jsonl").open("rb") as f:
                    for line in f:
                        e = json.loads(line)
                        if e["case_id"] not in by_case:
                            continue
                        number += 1
                        if e["event"] == "scenario":
                            index.append(dict(group=g, case_id=e["case_id"], first=number))
                        out.write(line)
                        if e["event"] == "end":
                            index[-1]["last"] = number
        (dest / "index.json").write_text(json.dumps(index, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    transfer(Path(sys.argv[1]), Path(sys.argv[2]), "--expand" in sys.argv[3:])
