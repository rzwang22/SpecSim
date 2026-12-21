"""Atomic deterministic build. Each audit receives the same otherwise unpublished directory."""

from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import sys, subprocess, json
from .matrix import run
from .tables import tables

DATA = Path(__file__).resolve().parents[2] / "results/E017"


def inventory(out):
    items = {
        str(f.relative_to(out)): sha256(f.read_bytes()).hexdigest()
        for f in sorted(out.rglob("*"))
        if f.is_file()
    }
    return dict(
        files=len(items),
        collection=sha256(json.dumps(items, sort_keys=True).encode()).hexdigest(),
        tables={k: v for k, v in items.items() if "/" not in k},
    )


def build(dest):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp) / "runs"
        run(out)
        tables(out)
        for mod in ("reference", "event_check"):
            subprocess.run(
                [sys.executable, "-S", "-m", "experiments.E017." + mod, str(out)], check=True
            )
        meta = inventory(out)
        idx = DATA / "index.json"
        if idx.exists():
            index = json.loads(idx.read_bytes())
            if meta != index["stable"]:
                raise ValueError("collection")
            for path in [*meta["tables"], *index["examples"]]:
                if (out / path).read_bytes() != (DATA / path).read_bytes():
                    raise ValueError(path)
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        out.rename(dest)
        print("verified", meta["files"], meta["collection"])


if __name__ == "__main__":
    build(Path(sys.argv[1]))
