"""Fast fixed-commit proof for the small public subset and the complete index."""

import json
from .audit import (
    DATA,
    BASE,
    check,
    same,
    rows,
    digest,
    unique,
    case,
    name,
    clock,
    rebuild,
    verify,
    certificate,
    sha256,
    universe,
    pairs,
    boxes,
    FLOWS,
)
from .snapshot import expand
from .event_check import inspect
from .matrix import trial
from .check_views import verify_views
from .ledger import table


def run():
    index = json.loads((DATA / "index.json").read_bytes())
    meta = index["stable"]
    manifest = unique((r[0], r) for r in rows(DATA / "manifest.gz"))
    runs = unique(universe())
    cases = unique(rows(DATA / "cases.gz"), map(name, runs))
    hashes = {"raw/" + k + ".gz": v[5] for k, v in manifest.items()}
    hashes.update(meta["tables"])
    same(
        [len(hashes), sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()],
        [meta["files"], meta["collection"]],
        "set hash",
    )
    for f, h in {**meta["tables"], **index["inputs"]}.items():
        same(sha256((DATA / f).read_bytes()).hexdigest(), h, f)
    data = expand(DATA / "cpu.gz")
    pr = unique(rows(DATA / "prices.gz"))
    w = rebuild()
    same(w, rows(DATA / "work.gz")[0], "work keys")
    same(rows(DATA / "scores.gz"), [clock(w, data, pr)], "numerics")
    certificate(rows(DATA / "proof.gz")[0])
    ledger = {}
    links = []
    for k, g in runs.items():
        a, j, f, r, q, e, t, m = k
        n = name(k)
        row = manifest[n]
        same([row[1], row[2], row[-1]], [g, k, digest(cases[n])], n)
        if r == "IT":
            links.append([n, name(case(f, "L", q, e, t, m, a, j))])
    for f in FLOWS:
        for x, y in (("I", "L"), ("T", "L"), ("IT", "I"), ("IT", "T"), ("IT", "A")):
            links.append([name(case(f, x)), name(case(f, y))])
    pairs(cases, links, rows(DATA / "pairs.gz"))
    boxes(cases, rows(DATA / "boxes.gz"))
    for file in index["examples"]:
        same(sha256((DATA / file).read_bytes()).hexdigest(), hashes[file], file)
        (raw,) = rows(DATA / file)
        n = raw["events"][0]["case_id"]
        same(file, "raw/" + n + ".gz", "identity")
        k = manifest[n][2]
        p = pr[int(k[-1].split("_")[0])]["ticks"] if k[-1] != "P" else None
        same(inspect(raw, ledger), cases[n], n)
        same(verify(k, raw, p), cases[n], file)
        same(trial(tuple(k), p), [raw, cases[n]], "engine")
    verify_views(DATA, data)
    report = BASE / "reports/E018.md"
    if report.exists():
        check(table(DATA) in report.read_text(), "report numeric tables")
    print("fixed", len(cases), meta["collection"], len(index["examples"]), "examples")


if __name__ == "__main__":
    run()
