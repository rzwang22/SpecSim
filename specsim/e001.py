"""Run synthetic work graphs and export an audit trail."""

import argparse
import csv
import hashlib
import json
import os
import platform
import shlex
import subprocess
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .engine import Engine
from .policy import build_plan, label
from .stats import summarize
from .verification import TargetVerifier


def fixed_latency(durations):
    def cost(work):
        return durations[work.stage]
    return cost


def run_case(workload, case, events=None):
    if events is None:
        events = []
    if events:
        raise ValueError("event sink must start empty")
    try:
        plan = build_plan(workload, case["resources"], case.get("selection"),
                          case.get("registration"))
        verifier = TargetVerifier(case["private_targets"], plan.requests,
                                  single_position=plan.selection is None)
        latency = fixed_latency(case["duration_us"])
        engine = Engine(label(case["case_id"], "case_id"), plan, latency, verifier, events)
        return engine.run()
    except KeyError as exc:
        raise ValueError(f"missing input field or stage {exc}") from exc


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def export(events, summaries, directory):
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "events.jsonl").open("w", encoding="utf-8", newline="") as output:
        for event in events:
            output.write(encode(event) + "\n")
    with (directory / "summary.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(summaries[0]), lineterminator="\n")
        writer.writeheader()
        for row in summaries:
            writer.writerow({k: encode(v) if isinstance(v, dict) else v for k, v in row.items()})


def revision():
    """An unpacked review archive may have no Git metadata."""
    if not Path(".git").exists():
        return None, None

    def git(*args):
        return subprocess.check_output(["git", *args], text=True, stderr=subprocess.DEVNULL).strip()

    try:
        return git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))
    except (OSError, subprocess.CalledProcessError):
        return None, None


def dependencies():
    versions = {}
    for name in ("simpy", "pytest", "iniconfig", "packaging", "pluggy", "pygments",
                 "setuptools", "wheel"):
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            versions[name] = None
    return versions


def run(config, directory):
    if directory.exists():
        raise FileExistsError(f"output directory already exists: {directory}")
    sha, dirty = revision()
    raw = config.read_bytes()
    data = json.loads(raw)
    cases = data["cases"]
    if not cases or len({c["case_id"] for c in cases}) != len(cases):
        raise ValueError("expected distinct case IDs and at least one case")
    events, rows = [], []
    started = time.perf_counter_ns()
    for case in cases:
        stream = run_case(data["workloads"][case["workload"]], case)
        rows.append(summarize(stream))
        events.extend(stream)
    wall_ns = time.perf_counter_ns() - started
    export(events, rows, directory)
    command = ["python", "-m", "specsim.e001", "--config", os.path.relpath(config),
               "--output-dir", os.path.relpath(directory)]
    manifest = {
        "source": "synthetic", "time_unit": "us",
        "input": os.path.relpath(config), "input_sha256": hashlib.sha256(raw).hexdigest(),
        "command": shlex.join(command), "code_sha": sha, "dirty": dirty,
        "python": platform.python_version(), "dependencies": dependencies(),
        "determinism": {
            "sampling": False, "clock": "SimPy Environment.now",
            "phases": ["complete/release", "verify/invalidate", "publish", "dispatch"],
            "tie_break": "work ID, request order, sorted paths",
            "queue": "ready time, verification first, work ID",
        },
        "simulation_and_summary_wall_ns": wall_ns,
        "sha256": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                   for name in ("events.jsonl", "summary.csv")},
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)} cases, {len(events)} events, simulation + summary wall {wall_ns} ns")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args.config, args.output_dir)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
