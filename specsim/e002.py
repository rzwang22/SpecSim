"""E002 serial greedy decoding on editable synthetic inputs."""

import argparse
import csv
import hashlib
import json
import os
import platform
import shlex
import time
from pathlib import Path

from .decode import DraftTable, SerialPolicy
from .e001 import dependencies, encode, fixed_latency, revision
from .engine import Engine
from .policy import Plan, label
from .rounds import summarize_decode
from .verification import EOS, GreedyVerifier


def decode(*, mode, k, limit, target, drafts, case_id="decode", duration_us=None):
    if mode not in ("AR", "SD") or any(type(v) is not int or v < 0 for v in (k, limit)):
        raise ValueError("expected AR or SD, nonnegative integer k and limit")
    if duration_us is None:
        duration_us = {"D": 1000, "V": 4000}
    if any(type(duration_us.get(s)) is not int or duration_us[s] <= 0 for s in ("D", "V")):
        raise ValueError("expected positive integer stage durations")
    policy = SerialPolicy(0 if mode == "AR" else k)
    return Engine(case_id, Plan.empty_request("R"), fixed_latency(duration_us),
                  GreedyVerifier(target, limit), [], policy=policy,
                  draft_provider=DraftTable(drafts), limit=limit).run()


def write_csv(path, rows, fields):
    # Teach the CSV encoder to quote both CR and LF. Keep the historical LF
    # record terminator without normalizing any characters inside a field.
    class Records:
        def write(self, record):
            return output.write(record.removesuffix("\r\n") + "\n")

    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(Records(), fieldnames=fields, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)


def run(config, directory):
    if directory.exists():
        raise FileExistsError(f"output directory already exists: {directory}")
    sha, dirty = revision()
    raw = config.read_bytes()
    data = json.loads(raw)
    cases = data["cases"]
    if not cases or len({label(c["id"], "id") for c in cases}) != len(cases):
        raise ValueError("expected at least one case and distinct IDs")
    events, rounds, requests = [], [], []
    start = time.perf_counter_ns()
    for case in cases:
        table = data["draft_tables"][case["table"]]
        for mode in ("AR", "SD"):
            stream = decode(mode=mode, k=case["k"], limit=case["limit"],
                            target=case["private_target"], drafts=table,
                            case_id=case["id"] + "-" + mode, duration_us=data["duration_us"])
            rows, total = summarize_decode(stream)
            metadata = dict(mode=mode, k=0 if mode == "AR" else case["k"], limit=case["limit"])
            requests.append(total | metadata)
            rounds.extend(row | metadata for row in rows)
            events.extend(stream)
    elapsed = time.perf_counter_ns() - start

    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "events.jsonl").open("w", encoding="utf-8", newline="") as output:
        for event in events:
            output.write(encode(event) + "\n")
    fields = list(requests[0])
    write_csv(directory / "requests.csv", requests, fields)
    write_csv(directory / "rounds.csv", rounds, fields + ["round_id", "prefix", "created_us", "draft"])
    manifest = {
        "source": "synthetic", "time_unit": "us", "eos": EOS,
        "input": os.path.relpath(config), "input_sha256": hashlib.sha256(raw).hexdigest(),
        "code_sha": sha, "dirty": dirty, "python": platform.python_version(),
        "dependencies": dependencies(), "simulation_and_summary_wall_ns": elapsed,
        "command": shlex.join(["python", "-m", "specsim.e002", "--config",
                               os.path.relpath(config), "--output-dir", os.path.relpath(directory)]),
        "determinism": {"sampling": False, "clock": "SimPy Environment.now",
                        "order": "config order, AR then SD, one isolated environment per run",
                        "phases": ["complete/release", "verify/invalidate", "publish",
                                   "policy", "dispatch"]},
        "sha256": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                   for name in ("events.jsonl", "requests.csv", "rounds.csv")},
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    gaps = sum(r["stop_reason"].endswith("_uncovered") for r in requests)
    print(f"{len(requests)} runs ({gaps} uncovered), {len(rounds)} rounds, "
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
