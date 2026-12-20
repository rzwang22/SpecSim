"""Exact reviewed dependencies for Git checkouts and portable public exports."""

from pathlib import Path
import sys

BASE = "2dfe9162d0963d90fae38f272d81b6a9b9e83ac5"
TREE = "7e0828f9b6cff5ca025da56bfc8e96fdabab8757"
STAGES = dict(
    a0="226ec6d3ba1449e2a8077154d6a19922c3f5b331",
    a="9f7a43d41b1dbedb9e7d4cc30daf1085690cc236",
    b="da5dffe71f24cffb70e84aa8b61633bd7448f424",
    c="7b27e2263ca9be3e60424f6c3fbc4691b50b544b",
    d="929ce7e19c2e991c90ec0a7502da99fe02a7c0fe",
    links="2b930cabada22775e23d18f2c30044f6024a8a4a",
)


def snapshots():
    from experiments.E009.history import snapshots as previous

    yield from previous()
    code = ["specsim", "tests", "experiments"]
    yield "history-e010/" + BASE, BASE, code + ["requirements.lock", "pyproject.toml", "results"]
    for rev in STAGES.values():
        yield "history-e010/" + rev, rev, code


def verify(path):
    from hashlib import sha256

    for name, n in [
        ("E004-R1", 29),
        ("E005", 11),
        ("E006", 17),
        ("E007", 18),
        ("E007-R1", 13),
        ("E008", 112),
        ("E008-R1", 33),
        ("E009-A0", 8),
        ("E009", 129),
    ]:
        lines = (path / name / "stable.sha256").read_text().splitlines()
        if len(lines) != n:
            raise ValueError(name)
        for line in lines:
            digest, filename = line.split()
            actual = path / ("" if name == "E004-R1" else name) / filename
            if sha256(actual.read_bytes()).hexdigest() != digest:
                raise ValueError(str(actual))
    print("Verified 241 + 129 frozen objects")


if __name__ == "__main__":
    if sys.argv[1] == "--stages":
        for tag, rev in STAGES.items():
            print(tag, rev)
    else:
        verify(Path(sys.argv[1]))
