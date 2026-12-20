"""Synthetic E008-R1 publication probes. Generate legacy proofs only on the old revision."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path.cwd()))
from experiments.E007.check_analysis import check
from experiments.E007.contrast import contrast
from experiments.E007.counterfactual import search
from experiments.E007.hindsight import enumerate_paths
from experiments.E008.a0 import INPUT, execute
from specsim.e007 import run
from specsim.experiment_config import load_cases

DATA = Path("results/E008-R1")
VARIANTS = ("A1", "A2", "A3", "control")


def config(name):
    raw = json.loads(INPUT.read_bytes())
    for case in raw["cases"]:
        (r,) = case["requests"]
        r["capacity"] = 2 if name in ("A1", "control") else 3
        if name == "A3":
            r["scores"]["a"][-1][-1] = 110
        else:
            r["drafts"]["a"] = ["ab", "abc"] + (["ab"] if name != "control" else [])
            r["scores"]["a"].pop()
    return json.dumps(raw).encode()


def outcome(action):
    try:
        proof = action()
    except ValueError as exc:
        return str(exc)
    return [proof["fastest_ks"], proof["fastest_us"]]


def observe(name, freeze=False):
    with TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        cfg, out = Path(tmp) / "input.json", Path(tmp) / "run"
        cfg.write_bytes(config(name))
        run(cfg, out)
        contrast(cfg, out)
        old = DATA / f"{name}-legacy.jsonl"
        if freeze:
            with old.open("xb") as dst:
                subprocess.run(
                    [sys.executable, "-S", "experiments/E007/hindsight.py", "--config", cfg],
                    stdout=dst,
                    check=True,
                )
        (out / "hindsight.jsonl").write_bytes(old.read_bytes())
        audit = "accepted"
        try:
            check(cfg, out)
        except ValueError as exc:
            audit = str(exc)
        samples = []
        for c in load_cases(cfg.read_bytes(), shaped=True, extra_policies=("efficiency", "trim")):
            for m in c["models"]:
                sink = []
                try:
                    forced = execute(c, m, [0, 2], sink)
                except ValueError as exc:
                    forced = str(exc)
                samples.append(
                    dict(
                        case=c["id"],
                        model=m["id"],
                        normal=execute(c, m),
                        last_release=max(e["t_us"] for e in sink if e["event"] == "release"),
                        selections=sum(e["event"] == "select" for e in sink),
                        forced=forced,
                        producer=outcome(lambda: enumerate_paths(c, 6, m)),
                        auditor=outcome(lambda: search(c, m, 6)),
                    )
                )
        return dict(variant=name, old_proof_check=audit, samples=samples)


if __name__ == "__main__":
    for variant in VARIANTS:
        print(json.dumps(observe(variant, "--freeze" in sys.argv), sort_keys=True))
