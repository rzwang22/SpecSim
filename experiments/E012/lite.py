"""Opt-in only. Use public Git objects, never arbitrary working tree files."""

from pathlib import Path
import subprocess
import sys
from experiments.E011.pack_lite import bundle


def lite(dest):
    if dest.is_relative_to(Path.cwd()) or dest.suffix != ".zip":
        raise ValueError("choose a new ZIP path outside the checkout")
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    url = "https://github.com/rzwang22/SpecSim"
    readme = f"""SpecSim E012 exp/e012
{sha}
{url}/blob/{sha}/reports/E012.md
{url}/blob/{sha}/results/E012/index.json
git clone --branch exp/e012 {url}.git
cd SpecSim
git switch --detach {sha}
bash experiments/E012/reproduce.sh prepare
bash experiments/E012/reproduce.sh current
"""
    files = {"README.txt": readme.encode()}
    for name in (
        "index.json",
        "published/coverage.csv",
        "published/bands.csv",
        "published/interaction.csv",
    ):
        files[Path(name).name] = subprocess.check_output(["git", "show", f"{sha}:results/E012/{name}"])
    data = bundle(files, [])
    with dest.open("xb") as f:
        f.write(data)
    print(len(data), "bytes")


if __name__ == "__main__":
    lite(Path(sys.argv[1]).resolve())
