"""Lossless boundary between external integer records and the existing engine."""

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT / "plan.json").read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def bind(rid, prompt, ids, models):
    return sha256(canonical([rid, prompt, ids, models]).encode()).hexdigest()


def pack(ids):
    chars = []
    for i in ids:
        if type(i) is not int or not 0 <= i <= 50276:
            raise ValueError("invalid token id")
        chars.append("␃" if i == 0 else chr(0xf0000 + i))
    return "".join(chars)


def unpack(text):
    if not isinstance(text, str):
        raise ValueError("token string")
    ids = [0 if c == "␃" else ord(c) - 0xf0000 for c in text]
    if pack(ids) != text:
        raise ValueError("ambiguous token string")
    return ids
