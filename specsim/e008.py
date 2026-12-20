"""Finite online decode workloads. Raw events and offline analysis have separate inputs."""

import argparse
from hashlib import sha256
from itertools import chain
import os
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
import time

from .e001 import dependencies, encode, revision
from .e002 import write_csv
from .e006 import trials
from .experiment_config import decode, load_cases
from .flow_analysis import COLUMNS, analyze
from .flow_replay import TABLES, tables
from .online import simulate


def parse(raw):
    cases = load_cases(raw, shaped=True, extra_policies=("trim", "efficiency"), online=True)
    list(trials(cases))  # reject even a late collision before the first physical call
    return cases


def publish(directory, data, logs=None, effective=None, meta=None):
    if os.path.lexists(directory):
        raise FileExistsError(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as tmp:
        staged = Path(tmp)
        for name, rows in data.items():
            fields = TABLES.get(name) or COLUMNS[name]
            write_csv(staged / (name + ".csv"), rows, fields)
        if meta is not None:
            (staged / "effective.json").write_text(encode(effective) + "\n", encoding="utf-8")
            for name, records in logs.items():
                with (staged / (name + ".jsonl")).open("x", encoding="utf-8", newline="") as f:
                    for row in records:
                        f.write(encode(row) + "\n")
            digest = {p.name: sha256(p.read_bytes()).hexdigest() for p in staged.iterdir()}
            (staged / "manifest.json").write_text(encode(dict(meta, sha256=digest)) + "\n", encoding="utf-8")
        directory.mkdir()  # exclusive reservation after successful encoding
        done = []
        try:
            for p in sorted(staged.iterdir(), key=lambda p: p.name == "manifest.json"):
                os.link(p, directory / p.name)
                done.append(p)
        except BaseException:
            for p in done:
                dest = directory / p.name
                if dest.exists() and os.path.samestat(dest.lstat(), p.stat()):
                    dest.unlink()
            if not any(directory.iterdir()):
                directory.rmdir()
            raise


def rebuild(events, directory):
    with events.open(encoding="utf-8") as f:
        publish(directory, tables(decode(line) for line in f))


def run(config, directory):
    if os.path.lexists(directory):
        raise FileExistsError(directory)
    raw = config.read_bytes()
    cases = parse(raw)
    start = time.perf_counter_ns()
    streams, registrations, arrivals = {}, [], []
    for plan in trials(cases):
        calls = []
        key = plan["case_id"]
        stream = streams[key] = simulate(**plan, registrations=calls)
        registrations.extend(dict(case_id=key, seq=i, **r) for i, r in enumerate(calls, 1))
        notices = [[e["request_id"], e["t_us"]] for e in stream if e["event"] == "arrival"]
        schedule = sorted(plan["requests"], key=lambda r: r["arrival_us"])
        arrivals.append(
            dict(
                case_id=key,
                planned=len(schedule),
                arrived=len(notices),
                notices=notices,
                unarrived=len(schedule) - len(notices),
                unarrived_ids=[r["id"] for r in schedule[len(notices) :]],
            )
        )
    elapsed = time.perf_counter_ns() - start
    data = tables(chain.from_iterable(streams.values()))
    data.update(analyze(cases, streams, {s["case_id"]: s for s in data["summary"]}))
    sha, dirty = revision()
    meta = dict(
        protocol="online-1",
        source="synthetic",
        time_unit="us",
        input_sha256=sha256(raw).hexdigest(),
        trials=len(streams),
        events=sum(map(len, streams.values())),
        registrations=len(registrations),
        counts={n: len(rows) for n, rows in data.items()},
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
        dict(events=chain.from_iterable(streams.values()), registrations=registrations, arrivals=arrivals),
        dict(version=1, unit="us", cases=cases),
        meta,
    )
    print(f"{len(streams)} trials, {meta['events']} events, {len(registrations)} jobs, run wall {elapsed} ns")


if __name__ == "__main__":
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
    except (ValueError, OSError, TypeError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
