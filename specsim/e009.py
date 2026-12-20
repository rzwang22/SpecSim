"""Online admission experiments and stand-alone event replay."""

import argparse
from hashlib import sha256
from itertools import chain
import os
from pathlib import Path
import platform
import time

from .admission_metrics import TABLES2, tables
from .experiment_config import decode
from .publication import publish


def rebuild(events, directory):
    with events.open(encoding="utf-8") as f:
        publish(directory, tables(decode(line) for line in f), TABLES2)


def run(config, directory):
    from .admission_plan import parse_plan, plans
    from .admission_analysis import COLUMNS, analyze
    from .online import simulate
    from .e001 import dependencies, revision

    if os.path.lexists(directory):
        raise FileExistsError(directory)
    raw = config.read_bytes()
    doc = parse_plan(raw)
    matches = list(plans(doc))
    streams, registrations, arrivals = [], [], []
    elapsed = 0
    for tags, plan in matches:
        key = tags["case_id"]
        calls = []
        start = time.perf_counter_ns()
        log = simulate(**plan, registrations=calls)
        elapsed += time.perf_counter_ns() - start
        streams.append(log)
        registrations.extend(dict(case_id=key, seq=i, **r) for i, r in enumerate(calls, 1))
        planned = sorted(plan["requests"], key=lambda s: s["arrival_us"])
        notices = [[r["request_id"], r["t_us"]] for r in log if r["event"] == "arrival"]
        arrivals.append(
            dict(
                case_id=key,
                planned=len(planned),
                arrived=len(notices),
                notices=notices,
                unarrived=len(planned) - len(notices),
                unarrived_ids=[r["id"] for r in planned[len(notices) :]],
            )
        )
    data = tables(chain.from_iterable(streams))
    data.update(analyze(matches, data))
    sha, dirty = revision()
    meta = dict(
        protocol="online-2",
        source="synthetic",
        time_unit="us",
        input_sha256=sha256(raw).hexdigest(),
        trials=len(streams),
        events=sum(map(len, streams)),
        registrations=len(registrations),
        counts={k: len(v) for k, v in data.items()},
        python=platform.python_version(),
        dependencies=dependencies(),
        code_sha=sha,
        dirty=dirty,
        pythonhashseed=os.getenv("PYTHONHASHSEED"),
        simulation_wall_ns=elapsed,
    )
    publish(
        directory,
        data,
        TABLES2 | COLUMNS,
        dict(events=chain.from_iterable(streams), registrations=registrations, arrivals=arrivals),
        doc,
        meta,
    )
    print(
        f"{len(streams)} trials, {meta['events']} events, {len(registrations)} jobs, run wall {elapsed} ns"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--config", type=Path)
    group.add_argument("--events", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    a = parser.parse_args()
    try:
        (run if a.config else rebuild)(a.config or a.events, a.output_dir)
    except (ValueError, OSError, TypeError, KeyError, RuntimeError, IndexError, AttributeError) as exc:
        parser.error(str(exc))
