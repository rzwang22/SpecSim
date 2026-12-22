"""Strict JSONL decoding before a dictionary can discard duplicate keys."""

import gzip, json, math
from pathlib import Path


class Pairs(list):
    pass


def convert(value, addr):
    if isinstance(value, Pairs):
        out = {}
        for k, v in value:
            if k in out:
                raise ValueError(f"duplicate {addr}.{k}")
            out[k] = convert(v, addr + "." + k)
        return out
    if isinstance(value, list):
        return [convert(v, f"{addr}[{j}]") for j, v in enumerate(value)]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"nonfinite {addr}")
    return value


def decode(text):
    return convert(json.loads(text, object_pairs_hook=Pairs), "$")


def read(file):
    rows = []
    path = Path(file)
    with gzip.open(path, "rb") as src:
        for j, line in enumerate(src, 1):
            try:
                obj = decode(line.decode("utf8"))
                if rows and isinstance(rows[0], dict) and {"seed", "cal", "runs"} <= rows[0].keys():
                    raise ValueError("extra block record")
                rows.append(obj)
            except ValueError as e:
                raise ValueError(f"{path.name} line {j}: {e}") from e
    return rows
