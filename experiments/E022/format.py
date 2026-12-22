"""Format invariants only. No choice, ordering, deadlines or accounting."""

from pathlib import Path
from hashlib import sha256
import math, json
from experiments.evidence import read, decode

HERE = Path("experiments/E022")
ROOT = Path("results/E022")
BASE = "81b5e85bd1000fc51bb75b0d865bb22401a355cf"
N = tuple(f"N0{i}" for i in range(1, 9))
ARMS = ("I", "L", "H", "Q")


def require(ok, where):
    if not ok:
        raise ValueError(where)


def canon(x):
    return json.dumps(
        x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def same(v, g, where):
    if canon(v) != canon(g):
        raise ValueError(f"{where}: {str(v)[:125]} != {str(g)[:125]}")


def fields(x, names):
    require(
        type(x) is dict and set(x) == set(names.split()),
        "fields " + str(set(x) ^ set(names.split()) if isinstance(x, dict) else names),
    )


def array(x, n=None):
    require(type(x) is list and (n is None or len(x) == n), "list length")
    return x


def span(*v):
    require(all(type(t) is int and t >= 0 for t in v) and list(v) == sorted(v), "integer clock order")


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def one(p):
    rows = read(p)
    require(len(rows) == 1, f"{p.name} count")
    return rows[0]


def environment(env):
    names = ("machine", "system", "release")
    for k in names:
        require(type(env.get(k)) is str and env[k].strip(), k)
    versions = dict(
        l.split()[0].split("==")
        for l in Path("experiments/E012/collect.lock").read_text().splitlines()
        if "==" in l
    )
    same(
        env,
        dict(
            **{k: env[k] for k in names},
            python="3.12.13",
            versions=versions,
            threads=1,
            interop=1,
            deterministic=True,
            clock="perf_counter_ns",
            dtype="float32",
            device="cpu",
            attn="eager",
            kv=False,
        ),
        "env fields and versions",
    )


def specs(pr):
    fields(pr, "clocks empty")
    clocks = pr["clocks"]
    fields(clocks, "perf_counter thread_time process_time")
    avail = []
    for k in ("perf_counter", "thread_time", "process_time"):
        z = clocks[k]
        if z is None and k != "perf_counter":
            avail.append(False)
            continue
        fields(z, "resolution monotonic adjustable")
        r = z["resolution"]
        require(
            type(r) in (float, int)
            and math.isfinite(r)
            and r > 0
            and z["monotonic"] is True
            and type(z["adjustable"]) is bool,
            k + " resolution/metadata",
        )
        avail.append(True)
    array(pr["empty"], 128)
    return avail
