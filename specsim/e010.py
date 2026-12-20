"""Version 3 service objectives, physical execution and event-only verification."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import platform
import time

from .experiment_config import decode
from .publication import publish
from .service_replay import TABLES, rebuild_rows, replay


def flatten(streams):
    return {k: [r for table in streams.values() for r in table[k]] for k in TABLES}


def rebuild(events, directory):
    with events.open(encoding="utf8") as f:
        data = flatten(rebuild_rows(decode(line) for line in f))
    publish(directory, data, TABLES)


def run(config, directory):
    from .e001 import revision, dependencies
    from .online import simulate
    from .service_plan import normalize, plans
    from .service_analysis import analyze, COLUMNS

    if os.path.lexists(directory):
        raise FileExistsError(directory)
    raw = config.read_bytes()
    doc = normalize(raw)
    items = list(plans(doc))
    results, events, jobs, arrivals = {}, [], [], []
    elapsed = 0
    for tag, plan in items:
        key = tag["case_id"]
        calls = []
        start = time.perf_counter_ns()
        log = simulate(**plan, registrations=calls)
        elapsed += time.perf_counter_ns() - start
        events.extend(log)
        physical = [{k: e[k] for k in ("t_us", "work_id", "stage")} for e in log if e["event"] == "start"]
        if calls != physical:
            raise ValueError(f"{key} registration mismatch")
        jobs.extend(dict(call, case_id=key, seq=i) for i, call in enumerate(calls, 1))
        observed = [[e["request_id"], e["t_us"]] for e in log if e["event"] == "arrival"]
        planned = sorted(plan["requests"], key=lambda r: r["arrival_us"])
        n = len(observed)
        arrivals.append(
            dict(
                case_id=key,
                planned=len(planned),
                arrived=n,
                notices=observed,
                unarrived=len(planned) - n,
                unarrived_ids=[r["id"] for r in planned[n:]],
            )
        )
        results[key] = replay(log)
    data = flatten(results) | analyze(items, results)
    code, dirty = revision()
    meta = dict(
        protocol="online-3",
        source="synthetic",
        time_unit="us",
        code_sha=code,
        dirty=dirty,
        dependencies=dependencies(),
        python=platform.python_version(),
        pythonhashseed=os.getenv("PYTHONHASHSEED"),
        simulation_wall_ns=elapsed,
        counts={k: len(v) for k, v in data.items()},
        trials=len(items),
        events=len(events),
        input_sha256=sha256(raw).hexdigest(),
        registrations=len(jobs),
    )
    publish(
        directory,
        data,
        TABLES | COLUMNS,
        dict(events=events, registrations=jobs, arrivals=arrivals),
        doc,
        meta,
    )
    print(f"{len(items)} trials {len(events)} events {len(jobs)} jobs, simulation wall {elapsed} ns")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", type=Path)
    mode.add_argument("--events", type=Path)
    cli.add_argument("--output-dir", type=Path, required=True)
    a = cli.parse_args()
    try:
        (run if a.config else rebuild)(a.config or a.events, a.output_dir)
    except (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError, RuntimeError) as exc:
        cli.error(str(exc))
