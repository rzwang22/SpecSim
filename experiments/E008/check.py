"""Standard-library input audit. The manifest binds files but does not supply business answers."""

import argparse
import csv
from hashlib import sha256
from itertools import groupby, zip_longest
from pathlib import Path
import sys
import re

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.E006.ledger import SCHEMA, KEYS, cell, encoded
from experiments.E008.reference import inspect
from experiments.E008.comparisons import evaluate
from specsim.experiment_config import decode, load_cases

S = dict(SCHEMA)
S["requests"] += (
    " rank completed censored_wait_us ttft_censored ttft_decode_us e2e_us service_us tpot_decode_us"
)
S["summary"] += " status active_span_us idle_us peak_queue queue_area_us system_area_us window_tokens_per_s"
for field in "wait_us ttft_decode_us e2e_us service_us tpot_decode_us gap_us commit_gap_us".split():
    S["summary"] += "".join(" " + field + "_" + suffix for suffix in ("n", "mean", "p50", "p95"))
S.update(
    tokens="case_id request_id position token t_us gap_us commit_index commit_gap_us",
    intervals="case_id start_us end_us queued system resident work_id stage",
    quotes="case_id step select_us n B clipped k L P H idle numerator V_us fallback penalty_us step_us chosen work_id",
)
FACTS = tuple(S)
BASE = "group model B policy case_id"
PAIR = BASE + " reference reference_id"
METRICS = "e2e_us_mean e2e_us_p95 late_wait_us late_ttft_us".split()
S.update(
    members=BASE + " status covered drain_us active_span_us rank ar_reused service_duplicate_of "
    "late_n " + " ".join(METRICS),
    pairs=PAIR
    + " reason span_delta_us drain_delta_us speedup"
    + "".join(" " + k + "_delta" for k in METRICS),
    counts=PAIR + " offered_n valid_n common_n all_six_n" + "".join(f" {k}_n {k}_common_n" for k in METRICS),
    best=BASE + " best_budgets best_trim_us vs_best_us",
)
K = dict(
    KEYS,
    tokens="case_id request_id position",
    intervals="case_id start_us",
    quotes="case_id step k",
    members="case_id B",
    pairs="case_id reference_id",
    counts="case_id reference_id",
    best="case_id",
)


def verify_csv(directory, name, expected):
    path = directory / (name + ".csv")
    columns, keys = S[name].split(), K[name].split()
    wanted = {}
    for row in expected:
        key = tuple(cell(row[k]) for k in keys)
        if key in wanted:
            raise ValueError(f"{name} ambiguous reference {key}")
        wanted[key] = row
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != columns:
            raise ValueError(f"{path.name} header expected {columns}")
        for i, values in enumerate(reader, 2):
            if len(values) != len(columns):
                raise ValueError(f"{path.name} record {i} width")
            got = dict(zip(columns, values))
            key = tuple(got[k] for k in keys)
            if key not in wanted:
                raise ValueError(f"{path.name} key {keys}={key!r} extra or duplicate")
            row = wanted.pop(key)
            for k in columns:
                if got[k] != cell(row[k]):
                    raise ValueError(
                        f"{path.name} key {key!r} column {k} expected {cell(row[k])!r} got {got[k]!r}"
                    )
    if wanted:
        raise ValueError(f"{path.name} missing key {next(iter(wanted))!r}")


def compare_lines(directory, name, expected):
    with (directory / (name + ".jsonl")).open(encoding="utf-8") as f:
        for i, (a, b) in enumerate(zip_longest(expected, map(decode, f)), 1):
            if encoded(a) != encoded(b):
                first = a or b
                fields = sorted(
                    k
                    for k in (a or {}).keys() | (b or {}).keys()
                    if k not in (a or {}) or k not in (b or {}) or encoded(a[k]) != encoded(b[k])
                )
                raise ValueError(f"{name} {first['case_id']} row {i} fields {fields}")


def check(config, directory):
    raw = config.read_bytes()
    cases = load_cases(raw, shaped=True, extra_policies=("trim", "efficiency"), online=True)
    meta = decode((directory / "manifest.json").read_bytes())
    names = [n + ".csv" for n in S] + [
        "events.jsonl",
        "arrivals.jsonl",
        "registrations.jsonl",
        "effective.json",
    ]
    expected = dict(
        input_sha256=sha256(raw).hexdigest(),
        protocol="online-1",
        source="synthetic",
        time_unit="us",
        sha256={n: sha256((directory / n).read_bytes()).hexdigest() for n in names},
    )
    if encoded(decode((directory / "effective.json").read_bytes())) != encoded(
        dict(version=1, unit="us", cases=cases)
    ):
        raise ValueError("effective.json input fields")
    data, reg, arrival = {}, [], []
    lines = 0
    with (directory / "events.jsonl").open(encoding="utf-8") as f:
        groups = groupby(map(decode, f), lambda e: e["case_id"])
        for c in cases:
            for model in c["models"]:
                variants = [("ar_single", None)] + [(p, b) for p in c["policies"] for b in c["budgets"]]
                for p, b in variants:
                    key = c["id"] + "-" + model["id"] + "-" + p + ("" if b is None else f"-B{b}")
                    found, block = next(groups, (None, ()))
                    if key != found or key in data:
                        raise ValueError(f"events.jsonl expected unique case_id {key!r}, found {found!r}")
                    stream = list(block)
                    lines += len(stream)
                    try:
                        data[key], jobs, observed = inspect(key, c, model, p, b, stream)
                    except (
                        AssertionError,
                        KeyError,
                        IndexError,
                        ValueError,
                        TypeError,
                        AttributeError,
                    ) as exc:
                        # Enrich the shared ledger's field/seq errors with the trial identity.
                        reason = str(exc)
                        if " request " not in reason or "seq" not in reason:
                            pos = re.search(r"seq[ =](\d+)", reason)
                            row = (
                                stream[int(pos[1]) - 1]
                                if pos and 1 <= int(pos[1]) <= len(stream)
                                else stream[0]
                            )
                            work = (
                                row.get("work_id")
                                or row.get("producer")
                                or row.get("source")
                                or row.get("verification")
                            )
                            reason = (
                                f"seq {row.get('seq')} step {row.get('step')} "
                                f"request {row.get('request_id')!r} work {work!r} "
                                f"{row.get('event')} invalid input evidence {reason}"
                            )
                        raise ValueError(f"events.jsonl {key} {reason}") from exc
                    reg.extend(jobs)
                    arrival.append(observed)
        if next(groups, None):
            raise ValueError("events.jsonl extra trial")
    compare_lines(directory, "registrations", reg)
    compare_lines(directory, "arrivals", arrival)
    analysis = evaluate(cases, data)
    counts = {}
    for name in S:
        rows = [row for group in data.values() for row in group[name]] if name in FACTS else analysis[name]
        verify_csv(directory, name, rows)
        counts[name] = len(rows)
    expected.update(counts=counts, trials=len(data), registrations=len(reg), events=lines)
    for k, v in expected.items():
        if encoded(meta.get(k)) != encoded(v):
            raise ValueError(f"manifest.json {k}")
    print(
        f"Independent online reference matched {len(data)} trials, {lines} events, {len(reg)} jobs, "
        f"{len(counts)} tables ({sum(counts.values())} rows)"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=ROOT / "experiments/E008/cases.json")
    args = parser.parse_args()
    try:
        check(args.config, args.directory)
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
