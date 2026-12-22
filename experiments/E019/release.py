"""Build into a private temporary directory. Only publish after both independent passes."""

from pathlib import Path
from collections import Counter
import json, subprocess, sys
from experiments.E018.release import publish
from experiments.E013.work import read, sha
from specsim.switching import digest
from .engine import ROOT
from . import old, weights, matrix, ledger
from .freeze import freeze, bridge

EXAMPLES = [
    "A/raw/S08-IT-18001-1700-R-base.gz",
    "A/raw/S04-IT-18002-750-R-base.gz",
    "B/raw/S04-L-18001-0-R-reset17.gz",
    "C/raw/N01-A-19001-0-R-base.gz",
    "C/raw/N03-IT-19001-750-R-base.gz",
    "C/raw/N03-L-19001-750-R-base.gz",
    "C/raw/N04-A-19001-0-R-base.gz",
    "C/raw/N07-IT-19003-0-R-base.gz",
]
FLAT = ["people.tsv", "totals.tsv", "streams.tsv", "deployment.tsv"]
KEEP = [
    "A/lines.gz",
    "A/domain.gz",
    "B/noise.gz",
    "B/weights.gz",
    "C/numeric.gz",
    "C/focus.gz",
    "C/widths.gz",
]
ARCHIVE = [g + "/" + n + ".gz" for g in "ABC" for n in ("index", "cases", "jobs", "switch")] + [
    "A/panel.gz",
    "C/prices.gz",
]


def inventory(out):
    hashes = {p.relative_to(out).as_posix(): sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    groups = {}
    conditions = set()
    for g in "ABC":
        index = read(out / g / "index.gz")
        costs = Counter(s for k, jobs in read(out / g / "jobs.gz") for _, s, *_ in jobs)
        groups[g] = dict(
            runs=len(index),
            events=sum(q[1] for q in index),
            registered=sum(q[2] for q in index),
            stages=dict(costs),
        )
        for k, *_ in index:
            f, a, b, t, h, tag = k.split("-")
            conditions.add((f, a, b, t, h, tag == "tiered"))
    w = read(ROOT / "work.gz")[0]
    return dict(
        files=len(hashes),
        collection=digest(hashes),
        runs=sum(x["runs"] for x in groups.values()),
        conditions=len(conditions),
        groups=groups,
        tables={k: v for k, v in hashes.items() if "/raw/" not in k},
        examples={k: hashes[k] for k in EXAMPLES},
        inputs={k: sha(ROOT / k) for k in ["trace.gz", "work.gz", "prediction.gz", "cpu.gz"]},
        timing=dict(
            samples=sum(len(q) for _, _, q in w["order"]),
            keys=len(w["keys"]),
            copies=len(w["copies"]),
            cal=len(w["cal"]),
            repetitions=5,
            blocks=3,
            warm=2,
        ),
        counts=dict(
            A=1152,
            intersection=96,
            extra=92,
            passive=2,
            restarts=160,
            C=576,
            flows=16,
            new=8,
            sets=255,
            multisets=6435,
            directed_subset=56,
        ),
    )


def check_index(out):
    idx = inventory(out)
    if idx != json.loads((ROOT / "index.json").read_bytes()):
        raise ValueError("inventory")
    for k in KEEP + EXAMPLES + ARCHIVE + FLAT:
        dst = ROOT / (Path(k).name if k in KEEP else k)
        if (out / k).read_bytes() != dst.read_bytes():
            raise ValueError(k)
    print("verified", idx["files"], idx["collection"], flush=True)


def short():
    w, z = freeze()
    if [w] != read(ROOT / "work.gz") or z != read(ROOT / "prediction.gz"):
        raise ValueError("freeze")
    print("forecast", digest(w), bridge())


def build(out):
    short()
    old.run(out / "A")
    weights.run(out / "A", out / "B")
    matrix.run(out / "C")
    ledger.export(out)
    for mod in ("event_check", "audit"):
        subprocess.run([sys.executable, "-S", "-m", "experiments.E019." + mod, str(out)], check=True)
    check_index(out)


if __name__ == "__main__":
    publish(Path(sys.argv[1]), build)
