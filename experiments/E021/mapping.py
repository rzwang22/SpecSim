"""An offline, immutable input. Only the P/0 panel contributes to route construction."""

from pathlib import Path
from hashlib import sha256
import subprocess, json
from .history import PRE

N = tuple(f"N0{i}" for i in range(1, 9))
ARMS = ("A", "L", "IT")
ROOT = Path("results/E021")
FORECAST = Path("results/E020/forecast.tsv")


def digest(obj):
    return sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def parse(lines):
    if not lines or lines[0] != "tariff\tblock\tflow\tA\tL\tIT":
        raise ValueError("header")
    out = {}
    for line in lines[1:]:
        tag, b, f, a, l, i = line.split("\t")
        if (
            tag != "P"
            or b != "0"
            or f not in N
            or f in out
            or any(str(int(u)) != u or int(u) < 0 for u in [a, l, i])
        ):
            raise ValueError("P panel")
        out[f] = dict(zip(ARMS, map(int, [a, l, i])))
    if set(out) != set(N):
        raise ValueError("coverage")
    return {f: out[f] for f in N}


def freeze():
    data = FORECAST.read_bytes()
    if data != subprocess.check_output(["git", "show", PRE + ":" + str(FORECAST)]):
        raise ValueError("untrusted price")
    header, *body = data.decode().splitlines()
    costs = parse([header] + [s for s in body if s.startswith("P\t0\t")])
    result = dict(
        version=1,
        source=PRE,
        sha256=sha256(data).hexdigest(),
        predictions=costs,
        ticks=[sum(c[k] for c in costs.values()) for k in ARMS],
    )
    for name, arms in (("two", ARMS[1:]), ("three", ARMS)):
        best = {f: [a for a in arms if c[a] == min(c[k] for k in arms)] for f, c in costs.items()}
        result[name + "_optimal"] = best
        result[name] = route = {f: v[0] for f, v in best.items()}
        result["ticks"].append(sum(costs[f][route[f]] for f in N))
    result["digest"] = digest(result["two"])
    return result
