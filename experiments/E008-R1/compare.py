"""Compare freshly produced business data and frozen failure probes to the reviewed Git tree."""

from hashlib import sha256
from pathlib import Path
import sys


def compare(base, run):
    old = run / "source/runs"
    stage = run / "e008"
    for name, size in [
        ("E004-R1", 29),
        ("E005", 11),
        ("E006", 17),
        ("E007", 18),
        ("E007-R1", 13),
        ("E008", 112),
    ]:
        entries = (base / name / "stable.sha256").read_text().splitlines()
        if len(entries) != size:
            raise ValueError(f"{name} expected {size} files")
        if name == "E008":
            failures = probes = data = 0
        for line in entries:
            digest, filename = line.split()
            folder = "" if name == "E004-R1" else name
            original = base / folder / filename
            fresh = old / folder / filename
            if name == "E008":
                if "/" in filename or filename in ("main-events.jsonl", "compatibility.json"):
                    data += 1
                    fresh = stage / "compact" / filename
                    # gzip headers and compressor versions can vary across hosts.
                    # Audit the stored object and compare the actual JSONL payload.
                    if filename.endswith(".gz"):
                        import gzip

                        raw = (old / name / filename[:-3]).read_bytes()
                        if (
                            gzip.decompress(original.read_bytes()) != raw
                            or gzip.decompress(fresh.read_bytes()) != raw
                        ):
                            raise ValueError(f"{name} raw event mismatch {filename}")
                else:
                    historical = filename.endswith(("-before.jsonl", "-failed.txt", "-legacy.jsonl"))
                    failures += int(historical)
                    probes += int(not historical)
                    fresh = stage / filename
            if sha256(original.read_bytes()).hexdigest() != digest:
                raise ValueError(f"{name} invalid baseline digest {filename}")
            if original.read_bytes() != fresh.read_bytes():
                raise ValueError(f"{name} byte mismatch {filename}")
    if (failures, probes, data) != (14, 6, 92):
        raise ValueError("unexpected E008 categories")
    print(
        f"{run.name} matched review base: 88 historical + 112 E008 "
        f"({failures} historical evidence, {probes} current probes, {data} current business files)"
    )


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]))
