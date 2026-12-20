"""Derive anchor identities and every recorded field after verifying logs against inputs."""

import sys
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.E006.ledger import encoded
from experiments.E010.check import inputs, check
from specsim.experiment_config import decode


def verify_anchors(cfg, verified, path):
    _, items = inputs(cfg.read_bytes())
    expected = {}
    for tag, case, model in items:
        key = tag["case_id"]
        rows = verified[key]
        times = defaultdict(list)
        for token in rows["tokens"]:
            times[token["request_id"]].append(token["t_us"])
        shapes = [job for job in rows["works"] if job["stage"] == "V"]
        (summary,) = rows["slo"]
        expected[key] = dict(
            tag,
            actions=[d["a"] for d in rows["decisions"]],
            steps=len(rows["steps"]),
            times=dict(times),
            events=rows["event_count"],
            jobs=len(rows["works"]),
            drain_us=rows["summary"][0]["drain_us"],
            logical_rows=[s["L"] for s in shapes],
            physical_rows=[s["P"] for s in shapes],
            sync=[s["sync_us"] for s in rows["steps"]],
            passed=summary["passed"],
            joint_passed=summary["joint_passed"],
        )
    for raw in path.read_bytes().splitlines():
        item = decode(raw)
        if not isinstance(item, dict) or not isinstance(item.get("case_id"), str):
            raise ValueError("invalid anchor")
        key = item["case_id"]
        if key not in expected:
            raise ValueError(f"duplicate or unknown anchor {key}")
        row = expected.pop(key)
        if item.keys() != row.keys():
            raise ValueError(f"{key} anchor fields differ")
        for k, v in row.items():
            if encoded(item[k]) != encoded(v):
                raise ValueError(f"{key} {k} expected {v} observed {item[k]}")
    if expected:
        raise ValueError(f"missing anchor {next(iter(expected))}")
    print(f"Verified all fields of {len(items)} independently reconstructed anchors")


if __name__ == "__main__":
    cfg, out, anchors = map(Path, sys.argv[1:])
    verify_anchors(cfg, check(cfg, out), anchors)
