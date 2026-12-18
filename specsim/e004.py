"""CPU synthetic multi-request experiments."""

import argparse
import hashlib
import json
import os
import platform
import shlex
import time
from pathlib import Path

from .batches import simulate
from .e001 import dependencies, encode, revision
from .e002 import write_csv
from .policy import label
from .verification import EOS


def trials(data):
    """Each policy starts from fresh state and sees the same public workload."""
    used = set()
    for case in data["cases"]:
        options = data["defaults"] | case
        name = label(options.pop("id"), "case")
        requests = data["workloads"][options.pop("workload")]
        both = options.pop("both_orders", False)
        for mode in options.pop("modes", ["serial", "dual", "ar"]):
            for reverse in ((False, True) if both and mode == "dual" else (False,)):
                variant = mode + ("-reverse" if reverse else "")
                case_id = f"{name}-{variant}"
                if case_id in used:
                    raise ValueError(f"duplicate trial {case_id}")
                used.add(case_id)
                registration = []
                stream = simulate(requests, mode=mode, case_id=case_id, reverse=reverse,
                                  registrations=registration, **options)
                yield name, variant, stream, registration


def run(config, directory):
    from .batch_stats import REQUEST_FIELDS, STEP_FIELDS, WORK_FIELDS, replay

    if directory.exists():
        raise FileExistsError(f"output directory already exists: {directory}")
    sha, dirty = revision()
    raw = config.read_bytes()
    data = json.loads(raw)
    events, registrations = [], []
    works, steps, requests, summaries = [], [], [], []
    start = time.perf_counter_ns()
    for name, variant, stream, order in trials(data):
        physical, schedule, members, total = replay(stream)
        events.extend(stream)
        works.extend(physical)
        steps.extend(schedule)
        requests.extend(members)
        summaries.append(total | dict(case_name=name, variant=variant))
        # Preserve real process registration independently of semantic event order.
        for seq, row in enumerate(order, 1):
            registrations.append(dict(case_id=total["case_id"], variant=variant, seq=seq, **row))
    elapsed = time.perf_counter_ns() - start
    if not summaries:
        raise ValueError("expected at least one trial")

    directory.mkdir(parents=True, exist_ok=False)
    for filename, records in (("events.jsonl", events), ("registrations.jsonl", registrations)):
        with (directory / filename).open("w", encoding="utf-8", newline="") as output:
            for record in records:
                output.write(encode(record) + "\n")
    write_csv(directory / "works.csv", works, WORK_FIELDS)
    write_csv(directory / "steps.csv", steps, STEP_FIELDS)
    write_csv(directory / "requests.csv", requests, REQUEST_FIELDS)
    write_csv(directory / "summary.csv", summaries, list(summaries[0]))
    manifest = dict(
        source="synthetic", time_unit="us", eos=EOS, code_sha=sha, dirty=dirty,
        input=os.path.relpath(config), input_sha256=hashlib.sha256(raw).hexdigest(),
        command=shlex.join(["python", "-m", "specsim.e004", "--config", os.path.relpath(config),
                            "--output-dir", os.path.relpath(directory)]),
        python=platform.python_version(), dependencies=dependencies(),
        simulation_and_summary_wall_ns=elapsed, pythonhashseed=os.getenv("PYTHONHASHSEED"),
        determinism="one SimPy clock per trial, FIFO, greedy, release all before settlement",
        trials=len(summaries), events=len(events), registrations=len(registrations),
        works=len(works), steps=len(steps), requests=len(requests),
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir())})
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(summaries)} trials, {len(requests)} requests, {len(steps)} steps, "
          f"{len(works)} works, {len(events)} events, simulation + summary wall {elapsed} ns")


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
