"""Check a reachable publication outside every minimum-cost history."""

from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path.cwd()))
from experiments.E007.counterfactual import search
from experiments.E007.hindsight import enumerate_paths
from specsim.experiment_config import load_cases


def inspect():
    raw = Path("experiments/E008/a0.json").read_bytes()
    c = load_cases(raw, shaped=True, extra_policies=("trim", "efficiency"))[0]
    r = c["requests"][0]
    r.update(capacity=3, budget=2)
    m = c["models"][0]
    ties = enumerate_paths(c, 6, m)["fastest_ks"]
    r["drafts"]["ab"] = ["abc"]
    r["scores"]["ab"] = [["abc", 700]]
    valid = enumerate_paths(c, 6, m)
    assert valid == search(c, m, 6)
    result = dict(original_ties=ties, legal_paths=valid["paths"], fastest=valid["fastest_ks"])
    r["capacity"] = 2
    for name, rule in [("producer", lambda: enumerate_paths(c, 6, m)), ("checker", lambda: search(c, m, 6))]:
        try:
            result[name] = rule()["fastest_ks"]
        except ValueError as exc:
            result[name] = str(exc)
    return result


if __name__ == "__main__":
    print(json.dumps(inspect(), sort_keys=True))
