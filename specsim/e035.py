"""Synthetic serial proposal workloads and event-only audited tables."""

import argparse
import hashlib
import json
import os
import platform
import shlex
import time
from pathlib import Path

from .drafters import FACTORIES
from .e001 import dependencies, encode, revision
from .e002 import write_csv
from .policy import label
from .pool_stats import NODE_FIELDS, ROUND_FIELDS, WORK_FIELDS, replay
from .proposals import run_pool, select_all
from .verification import EOS


def fixed_selection(selection):
    if not isinstance(selection, dict):
        raise ValueError("expected prefix-to-paths selection")

    def select(nodes):
        root = next(n.path[:-1] for n in nodes if n.parent_id is None)
        if root not in selection:
            return select_all(nodes)
        paths = selection[root]
        ids = {n.path: n.node_id for n in nodes}
        if not isinstance(paths, (list, tuple)) or any(p not in ids for p in paths):
            raise ValueError("selection includes unknown path")
        return tuple(ids[p] for p in sorted(paths))

    return select


def simulate(*, method, target, limit, table=None, selection=None, **public):
    if method not in FACTORIES or (table is not None and not isinstance(table, dict)):
        raise ValueError("unknown method or invalid draft table")
    drafter = FACTORIES[method](table if table is not None else {})
    selector = select_all if selection is None else fixed_selection(selection)
    return run_pool(drafter=drafter, selector=selector, target=target, limit=limit, **public)


def run(config, directory):
    if directory.exists():
        raise FileExistsError(f"output directory already exists: {directory}")
    sha, dirty = revision()
    raw = config.read_bytes()
    data = json.loads(raw)
    streams, works, nodes, rounds, requests = [], [], [], [], []
    ids = set()
    start = time.perf_counter_ns()
    for case in data["cases"]:
        options = data.get("defaults", {}) | case
        case_id = label(options.pop("id"), "id")
        if case_id in ids:
            raise ValueError(f"duplicate case {case_id}")
        ids.add(case_id)
        if "table_name" in options:
            options["table"] = data["tables"][options.pop("table_name")]
        method = options["method"]
        events = simulate(case_id=case_id, target=options.pop("private_target"), **options)
        w, n, r, request = replay(events)
        streams.extend(events)
        works.extend(w)
        nodes.extend(n)
        rounds.extend(r)
        requests.append(request | dict(method=method, limit=options["limit"], rounds=len(r)))
    elapsed = time.perf_counter_ns() - start
    if not requests:
        raise ValueError("expected at least one case")
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "events.jsonl").open("w", encoding="utf-8", newline="") as output:
        for e in streams:
            output.write(encode(e) + "\n")
    write_csv(directory / "works.csv", works, WORK_FIELDS)
    write_csv(directory / "nodes.csv", nodes, NODE_FIELDS)
    write_csv(directory / "rounds.csv", rounds, ROUND_FIELDS)
    write_csv(directory / "requests.csv", requests, list(requests[0]))
    manifest = dict(
        source="synthetic", time_unit="us", eos=EOS, code_sha=sha, dirty=dirty,
        input=os.path.relpath(config), input_sha256=hashlib.sha256(raw).hexdigest(),
        command=shlex.join(["python", "-m", "specsim.e035", "--config", os.path.relpath(config),
                            "--output-dir", os.path.relpath(directory)]),
        python=platform.python_version(), dependencies=dependencies(),
        simulation_and_summary_wall_ns=elapsed, pythonhashseed=os.getenv("PYTHONHASHSEED"),
        determinism="one SimPy clock per case, serial, path-sorted publication, greedy, no sampling",
        events=len(streams), works=len(works), nodes=len(nodes), rounds=len(rounds),
        requests=len(requests), sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                       for p in sorted(directory.iterdir())})
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(requests)} requests, {len(rounds)} rounds, {len(works)} works, "
          f"{len(nodes)} nodes, {len(streams)} events, simulation + summary wall {elapsed} ns")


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
