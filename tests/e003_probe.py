"""Run on the E002 baseline as well as the revised engine."""
import json
from pathlib import Path

from specsim.decode import DraftTable
from specsim.e001 import encode, fixed_latency
from specsim.engine import Engine
from specsim.policy import build_plan
from specsim.verification import TargetVerifier


def probe(duration, omit_z):
    window = json.loads(Path("experiments/E001/cases.json").read_text())["workloads"]["window"]
    plan = build_plan(window, {"D": "draft", "V": "verify"})
    table = DraftTable({"": "ab", "a": "b"} if omit_z else {"": "ab", "a": "b", "z": "x"})
    reads, events = [], []

    def query(key, offset):
        value = table(key, offset)
        reads.append([engine.env.now, key, offset, value])
        return value

    engine = Engine("probe", plan, fixed_latency({"D": duration, "V": 3000}),
                    TargetVerifier({"R": "zx"}, plan.requests, single_position=True),
                    events, draft_provider=query)
    error = None
    try:
        engine.run()
    except KeyError as exc:
        error = repr(exc)
    return dict(d_us=duration, omit_z=omit_z, reads=reads, error=error,
                trace=[[e["t_us"], e["event"], e["work_id"], e.get("path", e.get("prefix"))]
                       for e in events if e["event"] in
                       ("start", "pending", "commit", "discard", "invalidate_work", "release", "retire")])


if __name__ == "__main__":
    for omit in (False, True):
        for t in (2000, 3000, 5000):
            print(encode(probe(t, omit)))
