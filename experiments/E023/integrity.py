"""Strict streaming JSONL and transactional post publication. Pure format layer."""

import json, os, shutil, tempfile, zlib
from pathlib import Path
from hashlib import sha256
from experiments.evidence import decode

HERE = Path("experiments/E023")
ROOT = Path("results/E023")
BASE = "7df88cf03f880a0f76cb15b05609aa303ee8063c"


def check(ok, note):
    if not ok:
        raise ValueError(note)


def wire(x):
    return json.dumps(
        x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def same(x, y, name):
    if wire(x) != wire(y):
        raise ValueError(f"{name}: {str(x)[:95]} != {str(y)[:95]}")


def digest(x):
    return sha256(wire(x)).hexdigest()


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def ended(seq):
    end = object()
    return next(seq, end) is end


class Fault(ValueError):
    def __init__(self, p, line, reason):
        self.path = Path(p)
        self.line = line
        self.reason = reason
        super().__init__(f"{self.path.name}:{line}: {reason}")


def lines(path):
    # End-of-member and CRC are required, even for a final member after a full row.
    with path.open("rb") as src:
        remaining = b""
        tail = b""
        while True:
            z = zlib.decompressobj(31)
            while not z.eof:
                chunk = remaining or src.read(32768)
                if not chunk:
                    raise EOFError("unfinished gzip member")
                decoded = z.decompress(chunk)
                remaining = z.unused_data
                parts = (tail + decoded).split(b"\n")
                tail = parts.pop()
                yield from parts
            remaining = remaining or src.read(32768)
            if not remaining:
                break
        if tail:
            yield tail


def exact(p, n=None, typ=dict):
    i = 0
    try:
        for raw in lines(p):
            check(n is None or i < n, "extra row")
            v = decode(raw.decode("utf8"))
            check(type(v) is typ, "wrong row type")
            i += 1
            yield v
        check(n is None or i == n, "short sequence")
    except (ValueError, EOFError, OSError, zlib.error) as e:
        raise Fault(p, i + 1, e) from e


def one(path):
    (x,) = exact(path, 1)
    return x


def publish(out, build, inspect):
    out.mkdir(parents=True, exist_ok=False)
    stage = "raw"
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        scratch = Path(d)
        try:
            result = build(scratch)
            if result["status"] == "complete":
                stage = "derived"
                inspect(scratch)
            else:
                check(result["status"] in ("incomparable", "missing", "invalid"), "unknown status")
        except Exception as err:
            reason = err.reason if isinstance(err, Fault) else err
            p = Path(getattr(err, "path", None) or getattr(err, "filename", None) or "inventory")
            name = (
                p.name
                if stage == "derived" or not p.parent.name.startswith("s")
                else "/".join(p.parts[-2:])
            )
            result = dict(
                status="missing" if isinstance(reason, FileNotFoundError) else "invalid",
                stage=stage,
                path=name,
                record=getattr(err, "line", None),
                error=f"{type(reason).__name__}: {(getattr(reason, 'strerror', None) or str(reason))[:230]}",
            )
        if result["status"] in ("complete", "incomparable"):
            for p in scratch.iterdir():
                if p.name != "summary.json":
                    os.replace(p, out / p.name)
        (out / "summary.json").write_bytes(wire(result) + b"\n")
        return result


def identity(experiment, s, p, j, f, a, n):
    table = p["tables"][a]
    return dict(
        version=experiment,
        session=s,
        block=p["seed"],
        panel=j // 8,
        flow=f,
        role=a,
        mirror=n,
        mapping=digest(table),
        rule=table[f],
        index=j,
    )


def bound(rows, plans, experiment):
    it = iter(rows)
    for sess in plans:
        for b in sess["blocks"]:
            for j, (f, a, n) in enumerate(b["order"]):
                x = next(it, None)
                check(type(x) is dict and type(x.get("price")) is int and x["price"] >= 0, "ns")
                same(
                    x,
                    dict(identity(experiment, sess["session"], b, j, f, a, n), price=x["price"]),
                    f"binding {b['seed']}/{j}",
                )
    check(ended(it), "additional observation")
