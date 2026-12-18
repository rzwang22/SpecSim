"""E003 synthetic asynchronous trials and synchronized greedy windows."""

import argparse
import hashlib
import json
import os
import platform
import shlex
import time
from dataclasses import replace
from pathlib import Path

from .decode import DraftTable, SerialPolicy
from .e001 import dependencies, encode, fixed_latency, revision
from .e002 import write_csv
from .engine import Engine
from .parallel import WindowPolicy, micro
from .policy import Plan, Work, label
from .verification import EOS, GreedyVerifier
from .windows import WINDOW_FIELDS, summarize_windows


def simulate(*, mode, gamma, limit, target, drafts, case_id="decode", duration_us=None,
             reverse=False):
    if (mode not in ("AR", "SD", "PEARL") or type(gamma) is not int or gamma < 1
            or type(limit) is not int or limit < 0):
        raise ValueError("expected AR, SD or PEARL, positive integer gamma and nonnegative limit")
    if duration_us is None:
        duration_us = {"D": 1000, "V": 3000}
    if any(type(duration_us.get(s)) is not int or duration_us[s] <= 0 for s in ("D", "V")):
        raise ValueError("expected positive integer stage durations")
    if mode == "PEARL":
        policy = WindowPolicy(gamma)
    else:
        serial = SerialPolicy(gamma if mode == "SD" else 0)

        def policy(view):
            action = serial(view)
            return replace(action, mode=mode) if isinstance(action, Work) else action

    return Engine(case_id, Plan.empty_request("R"), fixed_latency(duration_us),
                  GreedyVerifier(target, limit, bonus=mode != "PEARL"), [],
                  policy=policy, draft_provider=DraftTable(drafts), limit=limit,
                  by_parent=True, audit=True, reverse=reverse).run()


def trials(data):
    timing = data["async"]
    for name, target in timing["targets"].items():
        for old_us in timing["old_us"]:
            for reverse in (False, True):
                order = "reverse" if reverse else "forward"
                case_id = f"async-{name}-{old_us}-{order}"
                events = micro(target=target, old_us=old_us, reverse=reverse, case_id=case_id,
                               drafts=timing["drafts"], verify_us=timing["verify_us"],
                               restart_us=timing["restart_us"])
                yield events, dict(strategy="ASYNC", gamma=None, limit=2, registration=order)
    for case in data["cases"]:
        for mode in ("AR", "SD", "PEARL"):
            case_id = label(case["id"], "id") + "-" + mode
            events = simulate(mode=mode, gamma=case["gamma"], limit=case["limit"],
                              target=case["private_target"], drafts=data["draft_tables"][case["table"]],
                              case_id=case_id, duration_us=case.get("duration_us", data["duration_us"]))
            yield events, dict(strategy=mode, gamma=0 if mode == "AR" else case["gamma"],
                               limit=case["limit"], registration="forward")


def run(config, directory):
    if directory.exists():
        raise FileExistsError(f"output directory already exists: {directory}")
    sha, dirty = revision()
    raw = config.read_bytes()
    data = json.loads(raw)
    events, windows, requests = [], [], []
    ids = set()
    start = time.perf_counter_ns()
    for stream, metadata in trials(data):
        case_id = stream[0]["case_id"]
        if case_id in ids:
            raise ValueError(f"duplicate case {case_id}")
        ids.add(case_id)
        rows, total = summarize_windows(stream)
        requests.append(total | metadata)
        windows.extend(row | metadata for row in rows)
        events.extend(stream)
    elapsed = time.perf_counter_ns() - start
    if not requests:
        raise ValueError("expected at least one request")
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "events.jsonl").open("w", encoding="utf-8", newline="") as output:
        for event in events:
            output.write(encode(event) + "\n")
    write_csv(directory / "requests.csv", requests, list(requests[0]))
    write_csv(directory / "windows.csv", windows, [*WINDOW_FIELDS, *metadata])
    manifest = {
        "source": "synthetic", "time_unit": "us", "eos": EOS,
        "input": os.path.relpath(config), "input_sha256": hashlib.sha256(raw).hexdigest(),
        "code_sha": sha, "dirty": dirty, "python": platform.python_version(),
        "dependencies": dependencies(), "simulation_and_summary_wall_ns": elapsed,
        "command": shlex.join(["python", "-m", "specsim.e003", "--config",
                               os.path.relpath(config), "--output-dir", os.path.relpath(directory)]),
        "runs": len(requests), "windows": len(windows), "events": len(events),
        "determinism": {"sampling": False, "clock": "SimPy Environment.now",
                        "order": "async forward/reverse, then AR, SD, PEARL per input",
                        "phases": ["complete/release", "ready/private staging", "verify/invalidate",
                                   "publish", "policy", "dispatch"]},
        "sha256": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                   for name in ("events.jsonl", "requests.csv", "windows.csv")},
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    gaps = sum(r["stop_reason"].endswith("_uncovered") for r in requests)
    print(f"{len(requests)} runs ({gaps} uncovered), {len(windows)} windows, "
          f"{len(events)} events, simulation + summary wall {elapsed} ns")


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
