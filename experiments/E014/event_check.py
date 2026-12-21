"""Only consume public event records to derive the replay tables."""

import gzip, json, sys
from pathlib import Path
from hashlib import sha256
from specsim.context_replay import reconstruct


def check(path):
    raw = path / "raw"
    tables = path / "replay"
    tables.mkdir()
    n = tokens = steps = 0
    receipt = sha256()
    for item in sorted(raw.glob("*.gz")):
        with gzip.open(item) as f:
            run = json.load(f)
        r = reconstruct(run["events"])
        if r["registrations"] != run["registrations"]:
            raise ValueError(item.name)
        n += 1
        tokens += len(r["tokens"])
        steps += len(r["steps"])
        payload = json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        receipt.update(payload)
        (tables / item.name).write_bytes(gzip.compress(payload, compresslevel=1, mtime=0))
    if n != 840:
        raise ValueError("replay count")
    print("Event replay", n, steps, tokens, receipt.hexdigest())


if __name__ == "__main__":
    check(Path(sys.argv[1]))
