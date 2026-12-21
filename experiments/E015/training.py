"""Fit on four streams only. No access to any oracle paths or held-out results."""

from itertools import product
from collections import Counter
from pathlib import Path
from multiprocessing import Pool
from tempfile import TemporaryDirectory
from hashlib import sha256
import sys
from experiments.E013.work import read, save, dump, DATA, E12
from .inputs import TRAIN, DS, BLOCKS, rate, inputs, arguments, run, canonical


def choose(sums):
    w = min(sums, key=lambda w: (sums[w], w.bit_count(), w))
    return w, list(sums.values()).count(sums[w]), sums[w]


def scan(k, out, trace, folder):
    d, w, f = k
    args = arguments(
        f"train/{d}-{w}-{f}", f, d, rule="mask", w=w, data=inputs(TRAIN, trace), curve=rate(0, folder)
    )
    raw, index = run(args, out)
    log = raw["events"]
    visits = [e["band"] for e in log if e["event"] == "route"]
    modes = "".join(e["chosen"] for e in log if e["event"] == "route")
    return dict(
        index,
        d=d,
        w=w,
        f=f,
        modes=modes,
        visits=[visits.count(b) for b in range(8)],
        drain=log[-1]["t_us"],
        busy={
            s: sum(e["duration_us"] for e in log if e["event"] == "start" and e["stage"] == s)
            for s in "DVW"
        },
    )


def freeze(rows):
    lookup = {(r["d"], r["w"], r["f"]): r for r in rows}
    if len(lookup) != len(rows) or len(rows) != 4096:
        raise ValueError("training keys")
    picks = {}
    for d in DS:
        total = {w: sum(lookup[d, w, f]["drain"] for f in TRAIN) for w in range(256)}
        w, ties, cost = choose(total)
        visits = list(map(sum, zip(*(lookup[d, w, f]["visits"] for f in TRAIN))))
        picks[str(d)] = dict(
            mask=w,
            ties=ties,
            total=cost,
            visits=visits,
            unused=[i for i, x in enumerate(visits) if not x],
            static="A" if total[0] <= total[255] else "S",
        )
    return picks


def grade(out, trace, timing):
    with Pool(5) as pool:
        rows = pool.starmap(scan, [(k, out, trace, timing) for k in product(DS, range(256), TRAIN)])
    return rows, freeze(rows)


def isolate(root, method):
    trace = root / "trace"
    timing = root / "timing"
    trace.mkdir()
    timing.mkdir()
    for fn in ("keys", "links", *BLOCKS):
        data = []
        for r in read(DATA / f"timing/{fn}.gz"):
            key = r[-1] if fn == "links" else r[0]
            if method == "only" and not key.startswith("train/"):
                continue
            if method == "inflate" and type(fn) == int and key.startswith("hold/"):
                r[1] *= 101
            data.append(r)
        save(timing / f"{fn}.gz", data)
    for fn in ("targets.jsonl.gz", "trees.jsonl.gz"):
        data = read(E12 / "trace" / fn)
        if method == "only":
            data = [r for r in data if r["id"][:3] in TRAIN]
        if method == "replace":
            # Exchange held traces across requests while preserving per-destination binding.
            mapping = {
                i: (i[:3] + "BCDA"["ABCD".index(i[-1])], r["binding"])
                for r in data
                if (i := r["id"])[:3] not in TRAIN
            }
            for r in data:
                if r["id"] in mapping:
                    r["id"] = mapping[r["id"]][0]
                    r["binding"] = mapping[r["id"]][1]
        save(trace / fn, data)
    return trace, timing


def train_only(out, trace, timing):
    rows, masks = grade(out, trace, timing)
    save(out / "training.gz", rows)
    dump(out / "masks.json", masks)
    return rows, masks, rate(0, timing).cells


def produce(out, verify=True):
    with TemporaryDirectory() as temp:
        baseline = train_only(out, *isolate(Path(temp), "only"))
    print(baseline[1], flush=True)
    if verify:
        evidence = []
        for method in ("inflate", "replace"):
            with TemporaryDirectory() as temp:
                trace, timing = isolate(Path(temp), method)
                trial = (*grade(None, trace, timing), rate(0, timing).cells)
                if trial != baseline:
                    raise ValueError(("leak", method))
                evidence.append(
                    dict(
                        change=method,
                        rows=len(trial[0]),
                        sha=sha256(canonical(trial).encode()).hexdigest(),
                    )
                )
        dump(out / "isolation.json", evidence)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        train_only(*(Path(p) for p in sys.argv[1:]))
    else:
        produce(Path(sys.argv[1]))
