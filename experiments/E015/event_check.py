"""An event-only pass. The supplied control must be drawn from a separate, verified manifest."""

from multiprocessing import Pool
from pathlib import Path
from hashlib import sha256
import gzip, json, sys
from specsim.route_replay import replay
from specsim.batch_stats import encode


def check(p, grants):
    raw = json.loads(gzip.decompress(p.read_bytes()))
    events = raw["events"]
    r = replay(events, grants)
    if (
        r["registrations"] != raw["registrations"]
        or r["facts"]["n"]["complete"] != 4
        or len(r["tokens"]) != 48
    ):
        raise ValueError(p)
    return sha256(
        encode(
            [
                r[k]
                for k in (
                    "facts",
                    "busy",
                    "modes",
                    "switches",
                    "registrations",
                    "tokens",
                    "choices",
                    "bills",
                )
            ]
        ).encode()
    ).hexdigest()


def event_check(root):
    grants = json.loads(gzip.decompress((root / "authorities.gz").read_bytes()))
    paths = sorted((root / "raw").rglob("*.gz"))
    expected = {
        p.relative_to(root / "raw").as_posix()[:-3]
        for p in paths
        if p.parent.name in ("offline", "flip")
    }
    if grants.keys() != expected:
        raise ValueError("grants")
    with Pool(5) as pool:
        keys = pool.starmap(
            check, [(p, grants.get(p.relative_to(root / "raw").as_posix()[:-3])) for p in paths]
        )
    print("replay", len(keys), len(grants), sha256(encode(keys).encode()).hexdigest())


if __name__ == "__main__":
    event_check(Path(sys.argv[1]))
