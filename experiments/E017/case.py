"""Short offline reconstruction of key outcomes and all published example traces."""

import json
from pathlib import Path
from experiments.E013.work import FLOWS, read, sha
from .reference import verify, same, check
from .event_check import checkcase
from .matrix import name, trial, starts


def run():
    home = Path("results/E017")
    base = {}
    for f in FLOWS:
        for r in ("IT", "L"):
            k = ("orig", "4902", 0, f, "tiered", r)
            raw, row = trial(k)
            checkcase(name(k), raw, row)
            same(verify(k, raw), row, f)
            base[f, r] = row
    d = []
    tt = []
    miss = []
    for f in FLOWS:
        x, y = base[f, "IT"], base[f, "L"]
        d.append(x["ticks"] - y["ticks"])
        for i, p in x["people"].items():
            q = y["people"][i]
            tt.append(p["ttft"] - q["ttft"])
            if p["state"] == "late" and q["state"] == "pass":
                miss.append(i)
    print("IT-L", d, sum(d) / len(d), sum(tt) / len(tt), max(tt), miss)
    if (home / "index.json").exists():
        meta = json.loads((home / "index.json").read_bytes())
        for path, h in (meta["stable"]["tables"] | meta["evidence"]).items():
            check(sha(home / path) == h, path)
        paths = set(meta["examples"])
        for case, kind, k, n, z, h, *_ in read(home / "manifest.gz"):
            path = "raw/" + case + ".gz"
            if path not in paths:
                continue
            paths.remove(path)
            check(h == sha(home / path), case)
            (raw,) = read(home / path)
            turn = raw["plan"][0]["step"] if kind == "reverse" else None
            b = starts(trial(k)[0])[turn - 1] if turn else None
            actual, row = trial(k, b)
            same(actual, raw, "engine")
            checkcase(case, raw, row)
            same(row, verify(k, raw, turn), "input")
        check(not paths, "examples")
        print("verified", len(meta["examples"]), "published examples")


if __name__ == "__main__":
    run()
