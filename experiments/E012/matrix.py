"""Expand fixed identities. AR duplicates in diagnostic namespaces are audit controls only."""

import argparse
from pathlib import Path
from .codec import PLAN, ROOT, canonical
from .adapter import requests, read

TRACE = ROOT.parents[1] / "results/E012/trace"


def variants(folder):
    yield "prob"
    yield "rank"
    if any(e["q"] == 0 for r in read(folder, "trees") for q in r["queries"] for e in q["edges"]):
        yield "positive"


def configs(folder, variant):
    by_name = {r["id"]: r for r in requests(folder, variant)}
    for i in range(1, 9):
        flow = f"S{i:02}"
        ids = [flow + c for c in "ABCD"]
        terms = {
            k: {
                name: dict(first_budget_us=f, period_us=p)
                for name, (f, p) in zip(ids, values, strict=True)
            }
            for k, values in PLAN["objectives"].items()
        }
        case = dict(
            id=flow,
            study=variant,
            requests=[by_name[k] for k in ids],
            m=PLAN["m"],
            budgets=[PLAN["B"]],
            models=PLAN["tariffs"],
            objectives=terms,
            d=PLAN["d"],
            x=PLAN["x"],
            y=PLAN["y"],
            policies=PLAN["policies"] if variant == "prob" else PLAN["ablation"],
            rules=PLAN["rules"] if variant == "prob" else ["deadline"],
            fixed=PLAN["fixed"] if variant == "prob" else [],
        )
        yield flow, dict(version=4, cases=[case])


def run_all(out, trace=TRACE):
    from specsim.e011 import run

    out.mkdir()
    for variant in variants(trace):
        for flow, cfg in configs(trace, variant):
            folder = out / variant / flow
            folder.mkdir(parents=True)
            path = folder / "input.json"
            path.write_text(canonical(cfg) + "\n")
            run(path, folder / "raw")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--trace", type=Path, default=TRACE)
    options = parser.parse_args()
    run_all(options.out, options.trace)
