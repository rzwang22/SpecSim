"""Resolve a physical batch before promoting softmax for diagnostic forwards."""

from hashlib import sha256
from pathlib import Path
import json, sys
from unittest.mock import patch
from .model import complete, summary, serial
from .backend import load, forward, inputs
from .work import dump, read, DATA, E12, CODES, canonical
from .structure import check


def identity(members):
    return sha256(
        canonical([{k: m[k] for k in ("id", "x", "prefix", "paths")} for m in members]).encode()
    ).hexdigest()


def resolve(r, groups=None, expected=None):
    kind, case, step, owner, n, path, row = r[:7]
    if kind not in ("full", "work") or any(type(t) != int for t in (step, n, row)):
        raise ValueError("source or index")
    source = list(complete()) if kind == "full" else read(DATA / "work.jsonl.gz")

    def find(seq):
        matches = [g["members"] for g in seq if (g["case"], g["step"]) == (case, step)]
        if len(matches) != 1:
            raise ValueError(("batch multiplicity", kind, case, step, len(matches)))
        return matches[0]

    frozen = find(source)
    batch = frozen if groups is None else find(groups)
    sig = identity(batch)
    if sig != identity(frozen) or expected is not None and expected != sig:
        raise ValueError("context digest")
    ids = [m["id"] for m in batch]
    if ids.count(owner) != 1 or len(set(ids)) != len(ids):
        raise ValueError("member")
    targets = {v["id"]: v["tokens"] for v in read(E12 / "trace/targets.jsonl.gz")}
    for m, layout in zip(batch, inputs(batch), strict=True):
        y = m["prefix"]
        if y != targets[m["id"]][: len(y)] or m["x"] != CODES[m["id"]]["ids"] + y:
            raise ValueError("context")
        check(m["x"], m["paths"], layout)
    i = ids.index(owner)
    m = batch[i]
    paths = [[]] + m["paths"]
    if len(m["prefix"]) != n or paths.count(path) != 1 or row != len(m["x"]) - 1 + paths.index(path):
        raise ValueError("probe identity")
    return batch, i, sig


def diagnose(out):
    torch, _, net = load()
    net.double()
    softmax = torch.nn.functional.softmax
    results = []
    calls = 0

    def promote(x, *args, **kwargs):
        nonlocal calls
        if x.dtype == torch.float64 and kwargs.get("dtype") == torch.float32:
            calls += 1
            kwargs["dtype"] = x.dtype
        return softmax(x, *args, **kwargs)

    with torch.inference_mode(), patch.object(torch.nn.functional, "softmax", promote):
        probes = json.loads((out / "model.json").read_bytes())["fp64"]
        side = out / "probe-context.json"
        signatures = json.loads(side.read_bytes()) if side.exists() else [p.get("context_sha256") for p in probes]
        for probe, expected in zip(probes, signatures, strict=True):
            r = probe["row"]
            try:
                m, i, sig = resolve(r, expected=expected)
                start = calls
                y = serial(net, m[i]["x"] + r[5])
                mid = calls
                z = forward(net, inputs(m))[0][i, r[6], :50277]
                if not start < mid < calls or not torch.isfinite(y - z).all():
                    raise ValueError("precision")
                results.append(
                    dict(
                        key=r[:7],
                        causal=summary(y),
                        tree=summary(z),
                        max_abs=float((y - z).abs().max()),
                    )
                )
            except Exception as exc:
                dump(out / "first-failure.json", dict(row=r, error=str(exc)))
                raise
    if not calls:
        raise ValueError("no promoted calls")
    dump(out / "precision.json", dict(promoted_softmax_calls=calls, checks=results))
    print(results)


if __name__ == "__main__":
    diagnose(Path(sys.argv[1]))
