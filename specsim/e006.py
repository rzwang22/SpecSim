"""Single active batch with explicit synthetic verification shapes."""
import argparse
from hashlib import sha256
import json
import os
import platform
import shlex
import time
from pathlib import Path

from .batches import simulate
from .e001 import dependencies, encode, revision
from .experiment_config import decode, load_cases
from .shape_tables import export, tables
from .verification import EOS


def trials(cases):
    seen = set()
    for case in cases:
        common = {key: case[key] for key in ("requests", "m", "d", "x", "y")}
        for model in case["models"]:
            rate = {k: v for k, v in model.items() if k != "id"}
            group = case["id"] + "-" + model["id"]
            variants = [("ar_single", dict(mode="ar_single"))]
            variants.extend((f"{p}-B{b}", dict(mode="single", selector=p, batch_budget=b))
                            for p in case["policies"] for b in case["budgets"])
            for variant, options in variants:
                key = f"{group}-{variant}"
                if key in seen:
                    raise ValueError(f"ambiguous combination of case/model IDs: {key}")
                seen.add(key)
                yield dict(case_id=key, v=rate, **common, **options)


def rebuild(events, directory):
    with events.open(encoding="utf-8") as stream:
        export(directory, tables(decode(line) for line in stream))


def comparisons(plans, summaries):
    """The runner orders each group with its own AR control first."""
    for plan, row in zip(plans, summaries, strict=True):
        if plan["mode"] == "ar_single":
            control = row
            continue
        covered = control["covered"] and row["covered"]
        valid = covered and row["drain_us"] > 0 and control["drain_us"] > 0
        yield dict(case_id=row["case_id"], control_id=control["case_id"], covered=covered,
                   speedup=control["drain_us"] / row["drain_us"] if valid else None,
                   delta_us=row["drain_us"] - control["drain_us"] if covered else None)


def run(config, directory, *, extra_policies=(), module="specsim.e006"):
    if directory.exists():
        raise FileExistsError(f"output already exists: {directory}")
    sha, dirty = revision()
    raw = config.read_bytes()
    cases = load_cases(raw, shaped=True, extra_policies=extra_policies)
    start = time.perf_counter_ns()
    events, registrations = [], []
    plans = list(trials(cases))  # Only controls. Steps arise at real completions.
    for plan in plans:
        order = []
        events.extend(simulate(**plan, registrations=order))
        registrations.extend(dict(case_id=plan["case_id"], seq=i, **entry)
                             for i, entry in enumerate(order, 1))
    data = tables(events)
    pairs = list(comparisons(plans, data["summary"]))
    elapsed = time.perf_counter_ns() - start
    export(directory, data)
    effective = dict(version=1, unit="us", cases=cases)
    (directory / "effective.json").write_text(encode(effective) + "\n", encoding="utf-8")
    for filename, records in (("events", events), ("registrations", registrations),
                              ("comparisons", pairs)):
        with (directory / f"{filename}.jsonl").open("w", encoding="utf-8", newline="") as out:
            for record in records:
                out.write(encode(record) + "\n")
    manifest = dict(
        source="synthetic", time_unit="us", model_version=1, eos=EOS, code_sha=sha, dirty=dirty,
        input=os.path.relpath(config), input_sha256=sha256(raw).hexdigest(),
        command=shlex.join(["python", "-m", module, "--config", os.path.relpath(config),
                            "--output-dir", os.path.relpath(directory)]),
        python=platform.python_version(), dependencies=dependencies(),
        pythonhashseed=os.getenv("PYTHONHASHSEED"), simulation_and_summary_wall_ns=elapsed,
        trials=len(plans), events=len(events), registrations=len(registrations), comparisons=len(pairs),
        counts={table: len(rows) for table, rows in data.items()},
        sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir())})
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(plans)} trials, {len(events)} events, {len(registrations)} processes, "
          f"simulation + summary wall {elapsed} ns")


def main(runner=run):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path)
    source.add_argument("--events", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.config:
            runner(args.config, args.output_dir)
        else:
            rebuild(args.events, args.output_dir)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
