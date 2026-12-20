"""Small, offline counterfactual search over all clipped-global prefix histories.

No simulation or production strategy imports. Evaluate each state from its
public trees first. Only the subsequent branch expansion inspects targets.
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from e005_reference import EOS, Tree, decide, match
from experiments.E006.reference import cost, proposal, rates


def choices(trees, limits, budget, rate, overhead):
    """Recover the global order by exhaustive parent-closed subset search."""
    if sum(len(t.scores) for t in trees) > 10:
        raise ValueError("exhaustive oracle supports at most ten published nodes")
    order = [(r, p) for r, p, _ in decide(trees, budget, "global")]
    kept = [(r, p) for r, p in order if len(p) < limits[r]]
    scores = {t.rid: t.scores for t in trees}
    quotes = []
    for k in range(len(kept) + 1):
        prefix = kept[:k]
        rows = [1 + sum(r == t.rid for r, _ in prefix) for t in trees]
        shape = cost(rate, rows)
        numerator = 1000*len(trees) + sum(scores[r][p] for r, p in prefix if not p.endswith(EOS))
        quotes.append(dict(k=k, numerator=numerator, L=shape["L"], P=shape["P"],
                           step_us=overhead + shape["duration_us"]))
    best = min(quotes, key=lambda q: (-Fraction(q["numerator"], q["step_us"]),
                                      q["step_us"], q["L"]))
    return kept, quotes, best["k"]


def enumerate_paths(case, budget, model):
    """Require a small initial batch and complete tapes on *every* branch."""
    specs = {s["id"]: s for s in case["requests"] if s["limit"]}
    limits = {r: s["limit"] for r, s in specs.items()}
    if len(specs) > min(case["m"], budget, 10) or sum(limits.values()) > 20:
        raise ValueError("expected a small batch, no waiters and sufficient root rows")
    rate = rates(model)
    overhead = case.get("d", 2) + case.get("x", 0) + case.get("y", 0)
    paths, states = [], []

    def expand(roots, ks, elapsed, local):
        if not roots:
            paths.append(dict(ks=ks, drain_us=elapsed, local=local))
            return
        if len(states) >= 10000:
            raise ValueError("exhaustive search exceeded small-sample state bound")
        trees = []
        for r, root in roots.items():
            spec = specs[r]
            scores, gap = proposal(spec, root)
            if gap is not None:
                raise ValueError("incomplete draft tape on counterfactual path")
            capacity = spec.get("capacity", 32)
            if len(scores) > capacity:
                raise ValueError(f"history {ks} request {r!r} root {root!r} publishes "
                                 f"{len(scores)} nodes above capacity {capacity}")
            trees.append(Tree(r, root, scores, spec.get("budget", spec.get("capacity", 32)+1), 0, 0))
        kept, quotes, chosen = choices(trees, limits, budget, rate, overhead)
        states.append(dict(history=ks, roots=roots, kept=[list(p) for p in kept],
                           quotes=quotes, chosen=chosen))
        for quote in quotes:
            k = quote["k"]
            remaining = {}
            for r, root in roots.items():
                selected = [p for who, p in kept[:k] if who == r]
                accepted, extra, reason = match(specs[r], root, selected)
                if reason == "target_uncovered":
                    raise ValueError("incomplete target tape on counterfactual path")
                output = (accepted[-1] if accepted else root) + extra
                if len(output) < limits[r] and not output.endswith(EOS):
                    remaining[r] = output
            expand(remaining, ks+[k], elapsed + quote["step_us"], local and k == chosen)

    expand(dict.fromkeys(specs, ""), [], 0, True)
    local, = [p for p in paths if p["local"]]
    shortest = min(p["drain_us"] for p in paths)
    return dict(case=case["id"], model=model["id"], budget=budget, paths=paths, states=states,
                local_ks=local["ks"], local_us=local["drain_us"], fastest_us=shortest,
                fastest_ks=[p["ks"] for p in paths if p["drain_us"] == shortest],
                regret_us=local["drain_us"] - shortest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "experiments/E007/cases.json")
    cases = json.loads(parser.parse_args().config.read_bytes())["cases"]
    for name in ("main", "low"):
        case, = [c for c in cases if c["id"] == name]
        budget, = case["budgets"]
        for label in ("exact2", "bucket2"):
            model, = [m for m in case["models"] if m["id"] == label]
            print(json.dumps(enumerate_paths(case, budget, model), sort_keys=True))
