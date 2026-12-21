"""Atomic rebuild; the CPU snapshot stays read-only."""

from pathlib import Path
import sys, subprocess, json
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
from experiments.E017.release import inventory
from experiments.E013.work import save
from .matrix import build
from .cost import extra, profile, report
from .bench import prices, work
from .freeze import DATA
from .matrix import label
from .answers import examine
from .snapshot import expand
from .segments import scan
from .summary import summary
from .ledger import table, people, box_rows


def publish(dest, action):
    def guard():
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)

    guard()
    with TemporaryDirectory(dir=dest.parent) as tmp:
        path = Path(tmp) / "new"
        path.mkdir()
        action(path)
        guard()
        path.rename(dest)


def render(out):
    w = work()
    data = expand(DATA / "cpu.gz")
    pr = prices(data)
    cases = build(out, extra(pr))
    profiles = list(profile(w, pr, {label(k): v for k, v in cases.items()}))
    save(out / "analysis.gz", profiles)
    save(out / "prices.gz", pr.items())
    save(out / "scores.gz", [examine(w, data)])
    save(out / "proof.gz", [scan()])
    (out / "paired.md").write_text(table(out))
    (out / "people.txt").write_text("\n".join(people(out)) + "\n")
    save(out / "effects.gz", box_rows(out))
    with (out / "cost.txt").open("x") as f, redirect_stdout(f):
        report(data, profiles)
    with (out / "b.txt").open("x") as f, redirect_stdout(f):
        summary(out)


def validate(out):
    for mod in ("event_check", "audit"):
        subprocess.run([sys.executable, "-S", "-m", "experiments.E018." + mod, str(out)], check=True)
    meta = inventory(out)
    idx = DATA / "index.json"
    if idx.exists():
        index = json.loads(idx.read_bytes())
        if meta != index["stable"]:
            raise ValueError("collection")
        for f in [*meta["tables"], *index["examples"]]:
            if (out / f).read_bytes() != (DATA / f).read_bytes():
                raise ValueError(f)
    print("verified", meta["files"], meta["collection"])


def release(out):
    render(out)
    validate(out)


if __name__ == "__main__":
    publish(Path(sys.argv[1]), release)
