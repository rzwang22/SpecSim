"""Run deterministic CPU tree selection trials or rebuild six tables from events."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shlex
import time

from .batches import simulate
from .budget_tables import export, tables
from .e001 import dependencies, encode, revision
from .policy import label
from .verification import EOS


def rebuild(events, directory):
    with events.open(encoding="utf-8") as stream:
        export(directory, tables(json.loads(line) for line in stream))


def run(config, directory):
    if directory.exists():
        raise FileExistsError(f"output directory already exists: {directory}")
    sha, dirty = revision()
    raw = config.read_bytes()
    events, registrations = [], []
    start = time.perf_counter_ns()
    for case in json.loads(raw)["cases"]:
        name = label(case["id"], "case")
        common = {k: case[k] for k in ("m", "x", "y", "d", "v") if k in case}
        variants = [(policy, dict(selector=policy, batch_budget=case["batch_budget"]))
                    for policy in case["policies"]]
        for policy, controls in [*variants, ("ar", dict(mode="ar"))]:
            case_id = f"{name}-{policy}"
            order = []
            events.extend(simulate(case["requests"], case_id=case_id, registrations=order,
                                   **common, **controls))
            registrations.extend(dict(case_id=case_id, seq=i, **entry)
                                 for i, entry in enumerate(order, 1))
    data = tables(events)
    elapsed = time.perf_counter_ns() - start
    export(directory, data)
    for filename, records in (("events", events), ("registrations", registrations)):
        with (directory / f"{filename}.jsonl").open("w", encoding="utf-8", newline="") as out:
            for record in records:
                out.write(encode(record) + "\n")
    manifest = dict(
        source="synthetic", time_unit="us", eos=EOS, code_sha=sha, dirty=dirty,
        input=os.path.relpath(config), input_sha256=sha256(raw).hexdigest(),
        command=shlex.join(["python", "-m", "specsim.e005", "--config", os.path.relpath(config),
                            "--output-dir", os.path.relpath(directory)]),
        python=platform.python_version(), dependencies=dependencies(),
        pythonhashseed=os.getenv("PYTHONHASHSEED"), simulation_and_summary_wall_ns=elapsed,
        trials=len(data["summary"]), events=len(events), registrations=len(registrations),
        counts={table: len(rows) for table, rows in data.items()},
        sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir())})
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(data['summary'])} trials, {len(events)} events, simulation + summary wall {elapsed} ns")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path)
    source.add_argument("--events", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.config:
            run(args.config, args.output_dir)
        else:
            rebuild(args.events, args.output_dir)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
