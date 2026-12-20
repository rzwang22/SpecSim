"""Quick probe for one exact case ID from the published runs table."""

import json
from pathlib import Path
import sys
from specsim.forest_plan import plans, normalize
from specsim.online import simulate
from specsim.forest_replay import replay
from experiments.E011.study import anchor
from experiments.E011.reference import inputs, expected, trajectory


def single(key):
    raw = Path(__file__).with_name("cases.json").read_bytes()
    tag, args = next((t, p) for t, p in plans(normalize(raw)) if t["case_id"] == key)
    _, case, rate = next(row for row in inputs(raw)[1] if row[0] == tag)
    jobs = []
    log = simulate(**args, registrations=jobs)
    replay(log)
    ref, _, _ = expected(tag, case, rate, log)
    observed = anchor(tag, log, jobs)
    assert trajectory(tag, ref) == observed
    return observed


if __name__ == "__main__":
    key = sys.argv[1] if len(sys.argv) > 1 else "shift-base-deadline_tree-B3#base@fill"
    print(json.dumps(single(key), ensure_ascii=False, indent=2))
