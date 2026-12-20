"""Standard-library input reference, including the complete external schedule."""

import argparse
import csv
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.E006.ledger import cell, encoded
from experiments.E008.check import S, K, FACTS, compare_lines
from experiments.E009.comparisons import HEADERS, KEYS, evaluate
from experiments.E009.reference import derive
from specsim.experiment_config import decode, fields, load_cases

HEAD = {name: S[name] for name in FACTS}
HEAD.update(
    decisions="case_id decision_id next_step t_us rule cap r q u lower a slots_before queue prior counts "
    "admitted deferred n k L P sync_us observed_us current_us later_us J error_us comparable quotes",
    admission_quotes="case_id decision_id a eligible chosen J current_L current_P current_fallback "
    "current_penalty_us current_V_us current_G later_L later_P later_fallback later_penalty_us later_V_us later_G",
    admission_requests="case_id request_id arrival_us first_eligible_us admit_us deferred_count deferred_us "
    "ordinary_us censored_wait_us first_commit_us stop_us completed max_commit_gap_us",
    **HEADERS,
)
KEY = dict(
    K,
    decisions="case_id decision_id",
    admission_quotes="case_id decision_id a",
    admission_requests="case_id request_id",
)
KEY.update(KEYS)


def inputs(raw):
    doc = fields(decode(raw), "$", ("version", "cases", "rules"), {})
    if (
        type(doc["version"]) is not int
        or doc["version"] != 2
        or not isinstance(doc["rules"], list)
        or not doc["rules"]
    ):
        raise ValueError("invalid version or rules")
    doc["cases"] = load_cases(
        json.dumps(dict(cases=doc["cases"])),
        shaped=True,
        online=True,
        extra_policies=("trim", "efficiency"),
    )
    items, seen = [], set()
    for case in doc["cases"]:
        variants = [("ar_single", None)] + [(p, b) for p in case["policies"] for b in case["budgets"]]
        for model in case["models"]:
            for p, b in variants:
                prefix = "-".join([case["id"], model["id"], p]) + (f"-B{b}" if b else "")
                for spec in doc["rules"]:
                    c = None
                    if isinstance(spec, dict) and list(spec) == ["cap"]:
                        c = spec["cap"]
                        if type(c) is not int or not 1 <= c <= case["m"]:
                            raise ValueError("invalid cap")
                        if c == case["m"]:
                            c = None
                        rule = "cap" if c else "fill"
                    elif spec in ("fill", "split", "split_guard"):
                        rule = spec
                    else:
                        raise ValueError("invalid rule")
                    key = prefix + "@" + rule + (str(c) if c else "")
                    if key in seen:
                        raise ValueError(f"duplicate trial {key}")
                    seen.add(key)
                    items.append(
                        (
                            dict(
                                case_id=key,
                                flow=case["id"],
                                model=model["id"],
                                m=case["m"],
                                policy=p,
                                B=b,
                                rule=rule,
                                cap=c,
                            ),
                            case,
                            model,
                        )
                    )
    return doc, items


def verify(directory, name, rows, schema=HEAD, indices=KEY):
    header, keys = schema[name].split(), indices[name].split()
    expected = {tuple(cell(r[k]) for k in keys): r for r in rows}
    if len(expected) != len(rows):
        raise ValueError(f"{name} duplicate reference")
    with (directory / (name + ".csv")).open(encoding="utf8", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != header:
            raise ValueError(f"{name} header")
        for record in reader:
            if len(record) != len(header):
                raise ValueError(f"{name} width")
            actual = dict(zip(header, record))
            index = tuple(actual[k] for k in keys)
            if index not in expected:
                raise ValueError(f"{name} unexpected or duplicate {index}")
            target = expected.pop(index)
            for k in header:
                if actual[k] != cell(target[k]):
                    raise ValueError(f"{name} {index} {k} expected {cell(target[k])!r} got {actual[k]!r}")
    if expected:
        raise ValueError(f"{name} missing {next(iter(expected))}")


def check(config, directory):
    raw = config.read_bytes()
    doc, items = inputs(raw)
    if encoded(doc) != encoded(decode((directory / "effective.json").read_bytes())):
        raise ValueError("effective.json input plan")
    events = 0
    data, jobs, notices = {}, [], []
    links = {}
    with (directory / "events.jsonl").open(encoding="utf-8") as f:
        groups = groupby(map(decode, f), lambda r: r["case_id"])
        for tag, case, model in items:
            key = tag["case_id"]
            name, block = next(groups, (None, ()))
            if key != name:
                raise ValueError(f"events.jsonl seq 1 expected {key} found {name}")
            log = list(block)
            events += len(log)
            data[key], calls, arrivals = derive(tag, case, model, log)
            decisions = [e for e in log if e["event"] == "decision"]
            actual = [d["a"] for d in decisions]
            expected = [d["a"] for d in data[key]["decisions"]]
            if encoded(expected) != encoded(actual):
                raise ValueError(f"{key} actions expected {expected} observed {actual}")
            links[key] = dict(
                tag, actions=actual, events=len(log), registrations=len(calls), decisions=len(actual),
                quotes=sum(len(d["offers"]) for d in decisions),
                drain_us=data[key]["summary"][0]["drain_us"],
            )
            jobs.extend(calls)
            notices.append(arrivals)
        if next(groups, None):
            raise ValueError("extra trial")
    compare_lines(directory, "registrations", jobs)
    compare_lines(directory, "arrivals", notices)
    analysis = evaluate(items, data)
    counts = {}
    for name in HEAD:
        table = (
            analysis[name] if name in analysis else [r for tables in data.values() for r in tables[name]]
        )
        verify(directory, name, table)
        counts[name] = len(table)
    names = [name + ".csv" for name in HEAD] + [
        "effective.json",
        "events.jsonl",
        "arrivals.jsonl",
        "registrations.jsonl",
    ]
    meta = decode((directory / "manifest.json").read_bytes())
    expected = dict(
        input_sha256=sha256(raw).hexdigest(),
        protocol="online-2",
        time_unit="us",
        source="synthetic",
        events=events,
        trials=len(items),
        registrations=len(jobs),
        counts=counts,
        sha256={n: sha256((directory / n).read_bytes()).hexdigest() for n in names},
    )
    for key, value in expected.items():
        if encoded(meta.get(key)) != encoded(value):
            raise ValueError(f"manifest.json {key}")
    print(
        f"Checked {len(items)} trials, {events} events, {len(jobs)} jobs, {len(HEAD)} tables, {sum(counts.values())} rows"
    )
    return links


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    a = parser.parse_args()
    try:
        check(a.config, a.directory)
    except (OSError, ValueError, TypeError, IndexError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
