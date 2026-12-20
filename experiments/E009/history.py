"""Select public historical fixtures by Git object for repository and portable reproduction."""

from pathlib import Path
from subprocess import check_output
import re
import sys

BASE = "addd7ede186cd5b9743d73c0b498c9605be9e7c4"
STAGES = {
    "a": "2e0aa480e6e48cb8b3cd667399bce59e2654ebad",
    "b": "6eaddc864de7fcdf66e9c174fbf0a8f20e7a2fe8",
    "guard": "72e0840e8e3d5bedff5c7698eb4899a7c0bda55a",
    "c": "6ba8596484b570244325d094c1cf895db914d1e3",
    "d": "d1dc8ffca4b623158707406679905f19372eb0f8",
    "proof": "18991a10095ae340c7f58a0456319bfa96329f9f",
}


def snapshots():
    def stages(name, command):
        runner = Path("experiments", name, "reproduce.sh").read_text()
        matches = re.findall(r"^    " + command + r" ([0-9a-f]{40}) ", runner, re.M)
        if not matches:
            raise ValueError(name)
        return matches

    for key, rev in [
        ("baseline-r1", "44b9ea3e759e770afb8fad6ef22ae7840e1e7553"),
        ("baseline-e004", "e67fcf727075eadf5a12f6304af6ff2014478092"),
        ("baseline", "7c889e6b15faedddb63042b9cc991eefd40c100f"),
    ]:
        yield key, rev, ["specsim"]
    code = ["specsim", "tests", "experiments"]
    for name, base, cmd in [
        ("E005", "58369f278f0608114570ddd5417cee543ccffdfb", "red"),
        ("E006", "fe9ca9b3822638e2067e441b9e0bcd184aa7927e", "red"),
        ("E007", None, "replay_failure"),
        ("E007-R1", "dd1b948ef0e7f1c448a328679160f32d7caddcf1", "red"),
        ("E008", None, "red"),
        ("E008-R1", "c22f2046b8fa4763435da8fc63ea9234723090dc", "old"),
    ]:
        for rev in stages(name, cmd) + ([base] if base else []):
            yield f"history-{name.lower()}/{rev}", rev, code
    for name, rev in [
        ("e008", "0fddc7c6275f3491bb6615c597b8dbc8ef6e48bc"),
        ("e008-r1", "12ceba39c1bae96532a5fb2b198b6cd2938c2584"),
        ("e009-a0", "c22f2046b8fa4763435da8fc63ea9234723090dc"),
    ]:
        yield f"history-{name}/{rev}", rev, ["results"]
    yield "history-e009/" + BASE, BASE, [*code, "requirements.lock", "pyproject.toml", "results"]
    for rev in STAGES.values():
        yield f"history-e009/{rev}", rev, code


def export(root):
    import io
    import tarfile

    for folder, rev, paths in snapshots():
        archive = check_output(["git", "archive", rev, *paths])
        with tarfile.open(fileobj=io.BytesIO(archive)) as src:
            for member in src:
                if member.isdir():
                    continue
                if not member.isfile() or ".." in Path(member.name).parts or member.name.startswith("/"):
                    raise ValueError(member.name)
                path = root / folder / member.name
                path.parent.mkdir(exist_ok=True, parents=True)
                with path.open("xb") as f:
                    f.write(src.extractfile(member).read())
                if member.mode & 0o111:
                    path.chmod(0o755)


if __name__ == "__main__":
    if sys.argv[1] == "--stages":
        for name, rev in STAGES.items():
            print(name, rev)
    else:
        export(Path(sys.argv[1]))
