"""Invoke with the E009 baseline on PYTHONPATH and its public results in the cwd."""

from pathlib import Path
import json
from experiments.E009.bounds import check
from contextlib import redirect_stdout
import io
import sys
from experiments.E009.archive import transfer

p = Path(sys.argv[1])
transfer(Path("results/E009"), p / "raw9", True)
src = Path("results/E009/anchors.jsonl").read_text().splitlines()
key = "wave-5-8-12-base-efficiency-B9@split"
index = next(i for i, s in enumerate(src) if json.loads(s)["case_id"] == key)
row = json.loads(src[index])
print(key)
for k, val in [
    ("actions", [5, 1, 8]),
    ("actions", [1, 4, 8]),
    ("events", 171),
    ("registrations", 5),
    ("m", 8),
    ("B", 8),
    ("cap", 2),
    ("path", [5, 1, 8]),
    ("gap_us", 1),
]:
    src[index] = json.dumps({**row, k: val})
    (p / "anchors.jsonl").write_text("\n".join(src) + "\n")
    try:
        with redirect_stdout(io.StringIO()):
            check(p / "raw9", p)
    except ValueError as e:
        print(k, val, "rejected", str(e))
    else:
        print(k, val, "accepted")
