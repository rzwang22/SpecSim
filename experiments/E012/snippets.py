"""First deterministic witnesses. Publish only the relevant complete rounds."""

from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import sys
from .codec import canonical, unpack
from .compare import logs


def snippets(matrix, out):
    wanted = defaultdict(dict)
    cases = {}
    for table in ("contrasts", "scores"):
        with gzip.open(out / (table + ".csv.gz"), "rt") as f:
            for r in csv.DictReader(f):
                if r["rule"] != "deadline":
                    continue
                sign = (
                    "gain"
                    if int(r["delta"]) > 0
                    else "loss"
                    if int(r["delta"]) < 0
                    else "swap"
                    if r["lost"] != "[]"
                    else ""
                )
                if sign:
                    cases.setdefault((r["contrast"], sign), r)
    for row in cases.values():
        for var, case in [("variant", "case_id"), ("ref_variant", "reference")]:
            wanted[row[var], row["flow"]].setdefault(row[case], set()).add(int(row["step"] or 1))
    example = json.loads((out / "examples.json").read_bytes())
    for ex in example.values():
        f = ex["id"][:3]
        wanted["prob", f].setdefault(f + "-fixed-root_only-B4#equal@fill", set()).add(
            len(ex["prefix"]) + 1
        )
    index = []
    with (out / "rounds.jsonl.gz").open("xb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as z:
            for (var, flow), records in sorted(wanted.items()):
                for key, events in logs(matrix / var / flow / "raw"):
                    if key not in records:
                        continue
                    for step in sorted(records[key]):
                        part = [e for e in events if e["step"] == step]
                        assert any(e["event"] == "sync" for e in part)
                        index.append([var, key, step, part[0]["seq"], part[-1]["seq"]])
                        z.write((canonical(dict(variant=var, events=part)) + "\n").encode())
    (out / "witnesses.json").write_text(
        json.dumps(dict(rounds=index, pairs=list(cases.values())), indent=2) + "\n"
    )


if __name__ == "__main__":
    snippets(*map(Path, sys.argv[1:]))
