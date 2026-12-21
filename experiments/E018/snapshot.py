"""Lossless column dictionary. Check order and the original object digest on expansion."""

from pathlib import Path
import sys
from .legacy import digest, rows, check


def expand(file):
    (obj,) = rows(file)
    names = obj.pop("names")
    hashes = sorted(obj["answers"])
    expected = obj.pop("sha")
    check(names == sorted(set(names)), "name dictionary")
    rec = []
    for b, j, k, t, a, *ns in obj["records"]:
        keys = ["total", "forward", "read", "calls", "head"]
        if len(ns) == 7:
            keys += ["build", "select"]
        check(type(k) is int and type(a) is int and k >= 0 and a >= 0, "negative dictionary entry")
        rec.append(
            dict(
                name=names[k],
                block=b,
                rep=j,
                at=t,
                answer=hashes[a],
                ns=dict(zip(keys, ns, strict=True)),
            )
        )
    obj["records"] = rec
    check(digest(obj) == expected and names == sorted({x["name"] for x in rec}), "lossless")
    return obj


if __name__ == "__main__":
    from experiments.E013.work import save
    from .bench import work, prices
    from .answers import examine

    (obj,) = rows(Path(sys.argv[1]))
    prices(obj)
    a = examine(work(), obj)
    print({k: len(v) if k == "mismatch" else v for k, v in a.items()})
    print("first", a["mismatch"][:1])
    names = sorted({x["name"] for x in obj["records"]})
    codes = sorted(obj["answers"])
    records = []
    for x in obj["records"]:
        ns = x["ns"]
        records.append(
            [
                x["block"],
                x["rep"],
                names.index(x["name"]),
                x["at"],
                codes.index(x["answer"]),
                *[
                    ns[k]
                    for k in ("total", "forward", "read", "calls", "head", "build", "select")
                    if k in ns
                ],
            ]
        )
    out = Path(sys.argv[2])
    save(out, [dict(obj, names=names, sha=digest(obj), records=records)])
    check(expand(out) == obj, "round trip")
    print("expanded digest", digest(obj))
