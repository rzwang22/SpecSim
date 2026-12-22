"""Rebuild all stable outputs from the frozen collection. Publish only after both checks."""

from pathlib import Path
from contextlib import redirect_stdout
from collections import defaultdict
import subprocess, sys, json
from experiments.E013.work import save, read, sha
from experiments.E018.release import publish
from experiments.E018.event_check import inspect
from specsim.switching import digest
from .bounds import study, summary, ROOT
from .matrix import run
from .tabulate import summarize, forecast
from .analysis import report
from .plan import check


def replay(out):
    ledger = defaultdict(dict)
    cases = dict(read(out / "cases.gz"))
    for p in sorted((out / "raw").iterdir()):
        (x,) = read(p)
        if inspect(x, ledger[p.stem.split("-")[2]]) != cases.pop(p.stem):
            raise ValueError(p.name)
    if cases:
        raise ValueError("lost case")
    print("event-only", sum(map(len, ledger.values())), flush=True)


def inventory(out):
    items = {p.relative_to(out).as_posix(): sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    return dict(
        files=len(items),
        collection=digest(items),
        tables={k: v for k, v in items.items() if not k.startswith("raw/")},
    )


def build(out):
    check()
    a = study()
    save(out / "bounds.gz", [a])
    with (out / "anchors.txt").open("x") as f, redirect_stdout(f):
        summary(a)
    with (out / "engine.txt").open("x") as f, redirect_stdout(f):
        run(out)
    forecast(out, out)
    summarize(out, out)
    replay(out)
    report(ROOT / "cpu", out)
    subprocess.run([sys.executable, "-S", "-m", "experiments.E020.checks", str(out)], check=True)
    index = inventory(out)
    if index != json.loads((ROOT / "business.json").read_bytes()):
        raise ValueError("business object set")
    for k, h in index["tables"].items():
        if sha(ROOT / k) != h:
            raise ValueError(k)
    for p in (ROOT / "examples").iterdir():
        if sha(p) != sha(out / "raw" / p.name):
            raise ValueError(p.name)
    print("stable", index["files"], index["collection"], flush=True)


if __name__ == "__main__":
    publish(Path(sys.argv[1]), build)
