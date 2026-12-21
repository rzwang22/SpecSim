"""Build privately. Publish a directory only after both audits and byte comparisons pass."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json, subprocess, sys
from .matrix import run
from .tables import export

DATA = Path(__file__).resolve().parents[2] / "results/E016"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def inventory(out):
    names = sorted(
        [out / "proof.gz", out / "manifest.gz", *out.glob("raw/*.gz"), *out.glob("tables/*")]
    )
    result = {str(p.relative_to(out)): sha(p) for p in names}
    return dict(
        files=len(names),
        collection=sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
        proof=result["proof.gz"],
        manifest=result["manifest.gz"],
        tables={k: v for k, v in result.items() if k.startswith("tables/")},
    )


def build(dest):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=dest.parent) as scratch:
        out = Path(scratch) / "trial"
        run(out)
        export(out)
        for mod in ("reference", "event_check"):
            subprocess.run(
                [sys.executable, "-S", "-m", "experiments.E016." + mod, str(out)], check=True
            )
        for p in [DATA / "manifest.gz", *(DATA / "tables").iterdir()]:
            if p.read_bytes() != (out / p.relative_to(DATA)).read_bytes():
                raise ValueError(p.name)
        meta = inventory(out)
        if (DATA / "index.json").exists() and meta != json.loads((DATA / "index.json").read_bytes())[
            "stable"
        ]:
            raise ValueError("collection mismatch")
        (out / "verified.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        out.rename(dest)
        print("verified", meta["collection"], flush=True)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
