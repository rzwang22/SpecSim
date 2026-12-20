"""Two-stage experiments. The event-only mode does not import the executor or input plan."""

import argparse
from hashlib import sha256
from itertools import groupby
import os
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from .batch_stats import encode
from .experiment_config import decode
from .forest_replay import replay, TABLES
from .publication import write_csv


def export(dest, folder, data, extra, columns):
    for name, header in columns.items():
        records = extra[name] if name in extra else (r for case in data.values() for r in case[name])
        write_csv(folder / (name + ".csv"), records, header)
    dest.mkdir()
    for f in sorted(folder.iterdir(), key=lambda x: x.name == "manifest.json"):
        os.link(f, dest / f.name)


def rebuild(events, directory):
    if os.path.lexists(directory):
        raise FileExistsError(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    with events.open() as f:
        for name, group in groupby(map(decode, f), lambda e: e["case_id"]):
            if name in data:
                raise ValueError("duplicate trial")
            data[name] = replay(list(group))
    if not data:
        raise ValueError("empty log")
    with TemporaryDirectory(dir=directory.parent) as tmp:
        export(directory, Path(tmp), data, {}, TABLES)


def run(config, directory):
    from .e001 import revision, dependencies
    from .online import simulate
    from .forest_plan import normalize, plans
    from .forest_analysis import analyze, TABLES as MORE

    if os.path.lexists(directory):
        raise FileExistsError(directory)
    raw = config.read_bytes()
    doc = normalize(raw)
    items = list(plans(doc))
    data = {}
    elapsed = events = registered = 0
    clocks = []
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as tmp:
        folder = Path(tmp)
        with (
            (folder / "events.jsonl").open("w") as stream,
            (folder / "registrations.jsonl").open("w") as jobs,
            (folder / "arrivals.jsonl").open("w") as arrivals,
        ):
            for tag, args in items:
                name = tag["case_id"]
                calls = []
                start = perf_counter_ns()
                log = simulate(**args, registrations=calls, selection_ns=clocks)
                elapsed += perf_counter_ns() - start
                data[name] = replay(log)
                events += len(log)
                registered += len(calls)
                if calls != [
                    {k: e[k] for k in ("stage", "t_us", "work_id")} for e in log if e["event"] == "start"
                ]:
                    raise ValueError(f"{name} physical identity")
                for i, c in enumerate(calls, 1):
                    jobs.write(encode(dict(c, case_id=name, seq=i)) + "\n")
                for event in log:
                    stream.write(encode(event) + "\n")
                seen = [[e["request_id"], e["t_us"]] for e in log if e["event"] == "arrival"]
                people = sorted(args["requests"], key=lambda r: r["arrival_us"])
                unseen = [r["id"] for r in people[len(seen) :]]
                arrivals.write(
                    encode(
                        dict(
                            case_id=name,
                            planned=len(people),
                            notices=seen,
                            arrived=len(seen),
                            unarrived=len(unseen),
                            unarrived_ids=unseen,
                        )
                    )
                    + "\n"
                )
        (folder / "effective.json").write_text(encode(doc) + "\n")
        extra = analyze(items, data)
        counts = {k: sum(len(t[k]) for t in data.values()) for k in TABLES}
        counts.update({k: len(rows) for k, rows in extra.items()})
        sha, dirty = revision()
        manifest = dict(
            protocol="online-4",
            source="synthetic",
            time_unit="us",
            code_sha=sha,
            dirty=dirty,
            python=platform.python_version(),
            dependencies=dependencies(),
            pythonhashseed=os.getenv("PYTHONHASHSEED"),
            simulation_wall_ns=elapsed,
            selection_wall_ns=sum(clocks),
            selection_calls=len(clocks),
            trials=len(items),
            counts=counts,
            events=events,
            registrations=registered,
            input_sha256=sha256(raw).hexdigest(),
        )
        export(directory, folder, data, extra, TABLES | MORE)
        manifest["sha256"] = {p.name: sha256(p.read_bytes()).hexdigest() for p in directory.iterdir()}
        with (directory / "manifest.json").open("x") as f:
            f.write(encode(manifest) + "\n")
    print(f"{len(items)} trials {events} events {registered} registrations")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--config", type=Path)
    group.add_argument("--events", type=Path)
    cli.add_argument("--output-dir", type=Path, required=True)
    a = cli.parse_args()
    try:
        (run if a.config else rebuild)(a.config or a.events, a.output_dir)
    except (ValueError, TypeError, IndexError, OSError, KeyError, AttributeError) as exc:
        cli.error(str(exc))
