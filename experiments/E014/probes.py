"""Preserve the four historical probes and add measured root and candidate rows."""

from pathlib import Path
import sys, json
from experiments.E013.work import DATA, dump, read
from experiments.E013.precision import resolve, diagnose


def run(out):
    out.mkdir()
    rows = read(DATA / "model/work.jsonl.gz")
    probes = [p["row"] for p in json.loads((DATA / "model/model.json").read_bytes())["fp64"]]
    probes += [
        max((r for r in rows if bool(r[5]) == child), key=lambda r: r[11]) for child in (False, True)
    ]
    records = []
    for r in probes:
        batch, idx, sig = resolve(r)
        widths = [len(v["x"]) + len(v["paths"]) for v in batch]
        records.append(
            dict(
                row=r,
                context_sha256=sig,
                index=idx,
                batch=[
                    dict(
                        id=v["id"],
                        prefix=v["prefix"],
                        x=v["x"],
                        paths=v["paths"],
                        padding=max(widths) - w,
                    )
                    for v, w in zip(batch, widths)
                ],
            )
        )
    dump(out / "model.json", dict(fp64=records))
    diagnose(out)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
