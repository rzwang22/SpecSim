"""Rebuild selected trial IDs with raw evidence in a fresh destination."""

import json
from pathlib import Path
import sys
from .codec import canonical
from .compare import actions
from .integer import reference, walk
from .matrix import TRACE, configs, variants
from specsim.forest_plan import plans, normalize
from specsim.online import simulate
from specsim.forest_replay import replay
from experiments.E011.reference import inputs, expected, trajectory
from experiments.E011.study import anchor


def one(label, dest):
    mode, key = label.split("/", 1)
    if mode not in variants(TRACE):
        raise ValueError(mode)
    cfg = next(c for f, c in configs(TRACE, mode) if f == key.split("-")[0])
    raw = canonical(cfg)
    tag, args = next((t, p) for t, p in plans(normalize(raw)) if t["case_id"] == key)
    _, case, fee = next(row for row in inputs(raw)[1] if row[0] == tag)
    jobs = []
    events = simulate(**args, registrations=jobs)
    replay(events)
    rows, _, _ = expected(tag, case, fee, events)
    stats, _ = walk(reference(TRACE), tag, events)
    assert trajectory(tag, rows) == anchor(tag, events, jobs)
    dest.mkdir()
    (dest / "flow.json").write_text(raw + "\n")
    (dest / "tag.json").write_text(canonical(tag) + "\n")
    for name, data in (
        ("events", events),
        ("registrations", [dict(r, case_id=key, seq=i) for i, r in enumerate(jobs, 1)]),
        ("actions", actions(events)),
        ("deliveries", rows["slo_tokens"]),
    ):
        (dest / (name + ".jsonl")).write_text("".join(canonical(r) + "\n" for r in data))
    print(label, stats, "passed", [r["request_id"] for r in rows["slo_requests"] if r["prefix_ok"]])


if __name__ == "__main__":
    labels = sys.argv[2:] or [
        "prob/S03-fixed-deadline_tree-B4#tiered@deadline",
        "prob/S03-fixed-tree_guard-B4#tiered@deadline",
    ]
    for i, name in enumerate(labels, 1):
        one(name, Path(sys.argv[1]) / str(i))
