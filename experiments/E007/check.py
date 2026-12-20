"""E007 input oracle. Rebuild the menu from the independent E006 global optimum."""
import argparse
from fractions import Fraction
from functools import partial
from itertools import accumulate
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.E006.check import check as verify
from experiments.E006.reference import EOS, check_stream as inspect, cost, same

PRICED = ("trim", "efficiency")


def alternatives(policy, trees, ordered, limits, rate, overhead):
    """All clipped prefixes, including roots. No input beyond this published decision."""
    clipped = [[r, p] for r, p, _ in ordered if len(p) == limits[r]]
    kept = [(r, p, phase) for r, p, phase in ordered if len(p) < limits[r]]
    scores = {tree.rid: tree.scores for tree in trees}
    increments = (0 if p.endswith(EOS) else scores[r][p] for r, p, _ in kept)
    quotes = []
    n = len(trees)
    for k, mass in enumerate(accumulate(increments, initial=1000*n)):
        # Quotes depend only on total rows. Executed member counts are checked separately.
        s = cost(rate, [n+k])
        q = dict(k=k, L=n+k, P=s["P"], H=s["H"], V_us=s["duration_us"],
                 fallback=s["fallback"], penalty_us=s["penalty_us"],
                 step_us=overhead+s["duration_us"])
        if policy == "efficiency":
            q["numerator"] = mass
        quotes.append(q)
    chosen = len(kept)
    if policy == "efficiency":
        chosen = max(quotes, key=lambda q: (Fraction(q["numerator"], q["step_us"]),
                                           -q["step_us"], -q["L"]))["k"]
    evidence = dict(order=[[r, p] for r, p, _ in ordered], clipped=clipped, chosen=chosen, quotes=quotes)
    return kept[:chosen], evidence


def check_stream(case, policy, budget, rate, stream):
    rule = partial(alternatives, policy) if policy in PRICED else None
    ref = inspect(case, policy, budget, rate, stream, prefix_rule=rule)
    analyses = []
    for event in stream:
        priced = rule is not None and event["event"] == "select"
        if ("analysis" in event) != priced:
            raise ValueError(f"seq {event['seq']} unexpected or missing analysis")
        if priced:
            analyses.append(event["analysis"])
    same(analyses, ref["records"].get("analysis", []), "prefix alternatives")
    return ref


def check(config, directory, manifest="manifest.json"):
    verify(config, directory, manifest, extra_policies=PRICED, oracle=check_stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=Path("experiments/E007/cases.json"))
    parser.add_argument("--manifest", default="manifest.json")
    args = parser.parse_args()
    check(args.config, args.directory, args.manifest)
