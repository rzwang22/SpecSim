"""One physical run per condition. No oracle trajectory is an input to dispatch."""

import sys
from itertools import product
from pathlib import Path
from experiments.E013.work import save, read, sha
from experiments.E017.matrix import measure
from experiments.E017.hand import setup
from specsim.priced import execute
from specsim.switching import digest
from .inputs import P, config, aliases, TIER


def key(f, r, q, e, t, arrival="orig", rotation=0, mode="P"):
    return (arrival, rotation, f, r, q, e, t, mode)


def label(k):
    return "-".join(map(str, k))


def boxes():
    for scope, l, h in P["pairs"]:
        for f, r in product(P["flows"] if scope == "all" else [scope], ("L", "IT")):
            yield (f, r, l, h), [key(f, r, q, e, 0) for q, e in [(l, l), (h, l), (l, h), (h, h)]]


def domain():
    main = P["main"]
    seen = set()
    for d, t in [(d, 0) for d in P["d"]] + [(main, t) for t in P["tau"]] + [(709, 0), (2358, 0)]:
        for f, r in product(P["flows"], ("L", "IT")):
            k = key(f, r, d, d, t)
            seen.add(k)
            yield ("anchor" if d in P["d"] else "inside"), k
    for f, r in product(P["flows"], P["controls"]):
        yield "control", key(f, r, main, main, 0)
    for _, cells in boxes():
        for k in cells:
            if k not in seen:
                seen.add(k)
                yield "split", k
    for a, j in [("spread", 0), ("gap", 0), *(("orig", j) for j in P["rotate"])]:
        for d, t, f, r in product(*P["variation"], P["flows"], ("L", "IT")):
            yield ("mix" if j else "arrival"), key(f, r, d, d, t, a, j)


def hand():
    for t in [124, 125, 126]:
        kw = setup("IT", t, False, 11847)
        kw.pop("fees")
        x = execute(**kw, archive_v1=True, d_quote=P["main"])
        log = x["events"]
        yield (
            next(e["t_us"] for e in log if e["event"] == "sync" and e["step"] == 2),
            log[-1]["t_us"],
            x,
        )


def stats(raw, sources):
    log = raw["events"]
    x = measure(log)
    if not log[-1]["covered"] or x["n"]["complete"] != 4:
        raise ValueError("not a complete formal run")
    for i, p in x["people"].items():
        a, b = TIER["ABCD".index(i[-1])]
        late = [max(0, u - p["arrival"] - a - j * b) for j, u in enumerate(p["delivery"])]
        p["tiered"] = dict(
            late=late,
            first_late=next((n for n, u in enumerate(late, 1) if u), None),
            max_late=max(late),
        )
    path = []
    for e in log:
        if e["event"] == "begin":
            slots = e["slots"]
        if e["event"] == "start" and e["stage"] == "V":
            path.append([slots, [[s["prefix"], s["paths"]] for s in e["inputs"]]])
    return dict(x, sources=sources, path=path)


def trial(k, lookup=None):
    a, j, f, r, q, e, t, mode = k
    extra = {}
    if mode != "P":
        b, s = mode.split("_")
        extra = dict(
            block=int(b), replace={"D": ("D1",), "V": ("V",), "R": ("D1", "V")}[s], lookup=lookup
        )
    raw = execute(archive_v1=True, **config(f, r, q, e, t, a, j, case=label(k), **extra))
    return raw, stats(raw, aliases(f, j))


def vector(x):
    if any(q["state"] not in ("pass", "late") or q["response"] is None for q in x["people"].values()):
        raise ValueError("complete requests required")
    ps = list(x["people"].values())
    return [
        x["ticks"],
        sum(p["ttft"] for p in ps),
        sum(p["response"] for p in ps),
        sum(p["first_late"] is None for p in ps),
        sum(p["tiered"]["first_late"] is None for p in ps),
    ]


def sub(a, b):
    return [x - y for x, y in zip(a, b, strict=True)]


def factor(cells):
    ll, hl, lh, hh = cells
    q, e = sub(hl, ll), sub(lh, ll)
    return [q, e, sub(sub(hh, lh), q)]


def divergence(a, b):
    for j, (x, y) in enumerate(zip(a["path"], b["path"]), 1):
        if x != y:
            return j
    if len(a["path"]) != len(b["path"]):
        return min(a["rounds"], b["rounds"]) + 1
    return None


def compare(x, y):
    person = {}
    for i, u in x["people"].items():
        v = y["people"][i]
        if x["sources"][i] != y["sources"][i]:
            raise ValueError("source")
        person[i] = [u[k] - v[k] for k in ("wait", "service", "ttft", "response")] + [
            int(a["first_late"] is None) - int(b["first_late"] is None)
            for a, b in ((u, v), (u["tiered"], v["tiered"]))
        ]
    return [sub(vector(x), vector(y)), person]


def tables(cases, out):
    pairs = []
    cells = []
    for k, x in cases.items():
        a, j, f, r, q, e, t, m = k
        if r == "IT":
            y = key(f, "L", q, e, t, a, j, m)
            pairs.append([label(k), label(y), *compare(x, cases[y])])
    for f in P["flows"]:
        for a, b in [("I", "L"), ("T", "L"), ("IT", "I"), ("IT", "T"), ("IT", "A")]:
            u, v = [key(f, r, P["main"], P["main"], 0) for r in (a, b)]
            pairs.append([label(u), label(v), *compare(cases[u], cases[v])])
    for (f, r, l, h), ks in boxes():
        ll, hl, lh, hh = [cases[k] for k in ks]
        cells.append(
            [
                [f, r, l, h],
                list(map(label, ks)),
                factor([vector(cases[k]) for k in ks]),
                [divergence(ll, hl), divergence(ll, lh)],
            ]
        )
    save(out / "pairs.gz", pairs)
    save(out / "boxes.gz", cells)
    print("pairs", len(pairs), "boxes", len(cells))


def build(out, extra=()):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    out.mkdir(exist_ok=True)
    raw = out / "raw"
    raw.mkdir()
    cases = {}
    manifest = []

    def record(group, k, lookup):
        if k in cases:
            raise ValueError("duplicate")
        data, row = trial(k, lookup)
        target = raw / (label(k) + ".gz")
        save(target, [data])
        manifest.append(
            [
                label(k),
                group,
                k,
                len(data["events"]),
                len(data["registrations"]),
                sha(target),
                digest(data["registrations"]),
                digest(row),
            ]
        )
        cases[k] = row

    for g, k in domain():
        record(g, k, None)
    for k, lookup in extra:
        record("measured", k, lookup)
    save(out / "manifest.gz", manifest)
    save(out / "cases.gz", [[label(k), x] for k, x in cases.items()])
    save(out / "hand.gz", hand())
    tables(cases, out)
    print("runs", len(cases), sum(r[3] for r in manifest), sum(r[4] for r in manifest))
    return cases


if __name__ == "__main__":
    build(Path(sys.argv[1]))
