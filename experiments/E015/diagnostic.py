"""Cross-backend comparison uses local causal rows as peers, never as historical substitutes."""

import json, platform, sys, subprocess, os
from pathlib import Path
from itertools import zip_longest
from experiments.E013.work import DATA, read


def compare(old, new, strict=False):
    identity = numeric = flips = alerts = 0
    first = None
    for j, (x, y) in enumerate(zip_longest(old, new)):
        if x and y and x[:7] == y[:7]:
            identity += 1
            numeric += x != y
        if y:
            flips += y[7] != y[8]
            alerts += y[11] > 0.001 or y[12] > 0.0001
        if x != y and first is None:
            first = dict(index=j, historical=x, local=y)
    if strict and first:
        raise ValueError(first)
    return dict(
        first=first,
        identity=identity,
        numeric=numeric,
        flips=flips,
        alerts=alerts,
        historical=len(old),
        local=len(new),
        max_abs=max((r[11] for r in new), default=None),
    )


def describe(dest):
    dec = lambda p: json.loads(p.read_bytes())
    hist = DATA / "model"
    rows = {
        k: compare(read(hist / (k + ".jsonl.gz")), read(dest / (k + ".jsonl.gz")))
        for k in ("full", "work")
    }
    stats = dec(dest / "model.json")
    identical = sorted(
        p.name
        for p in hist.iterdir()
        if p.is_file() and (dest / p.name).exists() and p.read_bytes() == (dest / p.name).read_bytes()
    )
    return dict(
        rows=rows,
        platform=[platform.system(), platform.machine(), platform.python_version()],
        local_reference=dec(dest.parent / "local-independent.json"),
        stats=stats["stats"],
        fp64=dec(dest / "precision.json")["promoted_softmax_calls"],
        live_differences=[
            r["flow"] for r in stats["live"] if r not in dec(hist / "model.json")["live"]
        ],
        matching_files=identical,
        historical_files=len(list(hist.iterdir())),
        historical_flip=dec(hist / "first-flip.json"),
    )


def run(root):
    dest = root / "local"
    os.environ.pop("SPECSIM_FETCH", None)
    for module, *args in [
        ("model", dest),
        ("precision", dest),
        ("row_check", dest, root / "local-independent.json", "diagnose"),
    ]:
        subprocess.run([sys.executable, "-m", "experiments.E013." + module, *args], check=True)
    report = describe(dest)
    (root / "diagnostic.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
