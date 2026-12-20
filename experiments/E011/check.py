"""Input-only standard-library verifier. Validate ledgers before comparing hashes."""

from hashlib import sha256
from itertools import groupby
from pathlib import Path
import argparse, sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.E006.ledger import encoded
from experiments.E008.check import compare_lines
from experiments.E009.check import verify
from experiments.E010.check import SCHEMA as OLD, INDEX as KEYS, EXTRA
from experiments.E011.reference import inputs, expected, trajectory
from experiments.E011.contrasts import HEAD, KEY, evaluate
from specsim.experiment_config import decode

SCHEMA = {k: v for k, v in OLD.items() if k not in EXTRA}
SCHEMA.update(
    cut_requests="case_id request_id evidence known_miss_at_cutoff pending_j pending_deadline_us",
    cut_summary="case_id known_miss_at_cutoff unresolved",
    frontier="case_id step producer policy t0 t_D C0 g H0 members k ids rows L physical_rows padding "
    "fallback penalty_us V_us C T M W N chosen",
    **HEAD,
)
INDEX = dict(
    KEYS, cut_requests="case_id request_id", cut_summary="case_id", frontier="case_id step k", **KEY
)


def check(config, directory, anchors=None):
    raw = config.read_bytes()
    doc, items = inputs(raw)
    if encoded(doc) != encoded(decode((directory / "effective.json").read_bytes())):
        raise ValueError("input identity")
    data, jobs, notices = {}, [], []
    events = 0
    with (directory / "events.jsonl").open() as src:
        groups = groupby(map(decode, src), lambda e: e["case_id"])
        for tag, c, rate in items:
            key, group = next(groups, (None, ()))
            if key != tag["case_id"]:
                raise ValueError(f"wrong trial {key}")
            log = list(group)
            try:
                rows, calls, arrival = expected(tag, c, rate, log)
            except (IndexError, TypeError, KeyError, AttributeError, AssertionError, ValueError) as exc:
                raise ValueError(f"{key} {exc}") from exc
            events += len(log)
            jobs.extend(calls)
            notices.append(arrival)
            data[key] = rows
        if next(groups, None):
            raise ValueError("extra trial")
    compare_lines(directory, "registrations", jobs)
    compare_lines(directory, "arrivals", notices)
    if anchors:
        with anchors.open() as f:
            for (tag, _, _), line in zip(items, f, strict=True):
                key = tag["case_id"]
                ref = trajectory(tag, data[key])
                actual = decode(line)
                if encoded(ref) != encoded(actual):
                    raise ValueError(f"{key} trajectory mismatch")
    extra = evaluate(items, data)
    counts = {}
    for name in SCHEMA:
        rows = extra[name] if name in extra else [r for trial in data.values() for r in trial[name]]
        verify(directory, name, rows, SCHEMA, INDEX)
        counts[name] = len(rows)
    names = [name + ".csv" for name in SCHEMA] + [
        "effective.json",
        "events.jsonl",
        "registrations.jsonl",
        "arrivals.jsonl",
    ]
    manifest = decode((directory / "manifest.json").read_bytes())
    facts = dict(
        protocol="online-4",
        source="synthetic",
        time_unit="us",
        events=events,
        registrations=len(jobs),
        trials=len(data),
        counts=counts,
        input_sha256=sha256(raw).hexdigest(),
        selection_calls=sum(s["select_us"] is not None for t in data.values() for s in t["steps"]),
        sha256={k: sha256((directory / k).read_bytes()).hexdigest() for k in names},
    )
    for k, v in facts.items():
        if encoded(manifest.get(k)) != encoded(v):
            raise ValueError(f"manifest {k}")
    print(
        f"Input verified {len(data)} trials {events} events {len(jobs)} jobs {len(counts)} tables {sum(counts.values())} records"
    )
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--config", required=True, type=Path)
    cli.add_argument("--anchors", type=Path)
    args = cli.parse_args()
    try:
        check(args.config, args.directory, args.anchors)
    except (ValueError, TypeError, KeyError, OSError, IndexError) as exc:
        cli.error(str(exc))
