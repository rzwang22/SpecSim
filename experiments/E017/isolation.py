"""Metamorphic checks. Make the first difference, or its absence, observable."""

from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from experiments.E013.work import read, save
from experiments.E016.fit import TIMING, fit, BLOCKS, HOLD
from .matrix import config, P, execute


def check():
    args = config(("orig", "4902", 125, "S05", "equal", "IT"))
    x = execute(**args)

    def vary(label, kw, expected):
        y = execute(**kw)
        for a, b in zip(x["events"], y["events"]):
            if a != b:
                print(label, a["seq"], a["t_us"], b["t_us"], a["event"], b["event"], a["request_id"])
                if (a["event"], a["request_id"]) != expected:
                    raise ValueError(label)
                return
        if expected or x != y:
            raise ValueError(label)
        print(label, "identical")

    alt = deepcopy(args)
    p = alt["requests"][0]
    p["private_target"] = "x" + p["private_target"][1:]
    vary("target", alt, ("target_read", "S05A"))
    alt = deepcopy(args)
    del alt["source"].first["S05A", ""]
    vary("unused", alt, None)
    alt = deepcopy(args)
    alt["requests"][2]["arrival_us"] += 1
    vary("arrival", alt, ("arrival", "S05C"))
    n = 0
    with TemporaryDirectory() as d:
        path = Path(d)
        for filename in ("keys.gz", "links.gz"):
            (path / filename).write_bytes((TIMING / filename).read_bytes())
        for j in BLOCKS:
            rows = read(TIMING / f"{j}.gz")
            for r in rows:
                if r[0].startswith("hold/"):
                    for k in [1, 3, 8] if "/D/" in r[0] else [1]:
                        r[k] *= 101
            save(path / f"{j}.gz", rows)
        for b in [None, *BLOCKS]:
            v, d, proof = fit(b, path)
            if fit(b) != (v, d, proof):
                raise ValueError("hold-out contamination")
            for f in HOLD:
                for rule in P["rules"]:
                    kw = config(("orig", str(b or "shape"), 0, f, "equal", rule))
                    if execute(**kw) != execute(**dict(kw, curve=v, fees=d)):
                        raise ValueError("hold-out")
                    n += 1
    print("hold x101", n, "identical")


if __name__ == "__main__":
    check()
