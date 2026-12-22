"""Rebuild deterministic products from one immutable capture. Never loads a model."""

from contextlib import redirect_stdout
from pathlib import Path
import json, sys, subprocess
from experiments.E013.work import sha
from .mapping import ROOT, digest
from .past import produce
from .route import matrix
from .publish import report


def build(out):
    out.mkdir(parents=True)
    with (out / "past.txt").open("x") as f, redirect_stdout(f):
        produce(out)
    rows = matrix(out)
    print(
        "event replay",
        len(rows),
        sum(r[3] for r in rows.values()),
        sum(r[4] for r in rows.values()),
        flush=True,
    )
    head = report(ROOT / "cpu", out, True)
    if head["state"] != "complete":
        raise ValueError(head["state"])
    subprocess.run([sys.executable, "-S", "-m", "experiments.E021.audit", str(out)], check=True)
    products = {str(p.relative_to(out)): sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    for name, value in products.items():
        if name.startswith("raw/"):
            continue
        if sha(ROOT / name) != value:
            raise ValueError(name)
    for p in (ROOT / "events").glob("*.gz"):
        if products["raw/" + p.name] != sha(p):
            raise ValueError(p.name)
    return dict(files=len(products), collection=digest(products), sha256=products)


if __name__ == "__main__":
    idx = build(Path(sys.argv[1]))
    if idx != json.loads((ROOT / "business.json").read_text()):
        raise ValueError("stable collection")
    print("stable", idx["files"], idx["collection"])
