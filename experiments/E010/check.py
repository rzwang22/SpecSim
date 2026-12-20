"""Pure stdlib input verification. Neither the event replayer nor the policies are imported."""

import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.E006.ledger import encoded
from experiments.E008.check import FACTS, compare_lines
from experiments.E009.check import HEAD, KEY, verify
from experiments.E010.comparisons import HEAD as EXTRA, KEY as ID, evaluate
from experiments.E010.reference import expected
from specsim.experiment_config import decode, fields, load_cases, require, integer

SINGLE = [*FACTS, "decisions", "admission_quotes", "admission_requests"]
SCHEMA = {k: HEAD[k] for k in SINGLE}
INDEX = {k: KEY[k] for k in SINGLE}
SCHEMA.update(
    slo_tokens="case_id request_id j delivered_us deadline_us late_us",
    slo_requests="case_id request_id arrival_us first_budget_us period_us state count ttft_us tpot_us "
    "first_ok tpot_ok joint_ok prefix_ok first_late_j late_count max_late_us overdue_pending",
    slo="case_id eligible completed censored_miss unknown passed prefix_rate first_n first_passed "
    "first_rate tpot_n tpot_passed tpot_rate joint_n joint_passed joint_rate",
    forecasts="case_id decision_id t_us a chosen C H score request_id rank j deadline_us scored "
    "predicted_us late_us actual_us error_us outcome",
    **EXTRA,
)
INDEX.update(
    slo_tokens="case_id request_id j",
    slo_requests="case_id request_id",
    slo="case_id",
    forecasts="case_id decision_id a rank",
    **ID,
)


def inputs(raw, *, selectors=()):
    doc = fields(decode(raw), "$", ("version", "cases"), {})
    require(type(doc["version"]) is int and doc["version"] == 3, "version", "expected integer 3")
    require(isinstance(doc["cases"], list), "cases", "expected list")
    controls = []
    for c in doc["cases"]:
        require(
            isinstance(c, dict) and all(k in c for k in ("objectives", "rules", "study")),
            "case",
            "missing plan",
        )
        controls.append({k: v for k, v in c.items() if k not in ("objectives", "rules", "study")})
    clean = load_cases(
        json.dumps(dict(cases=controls)), online=True, shaped=True, extra_policies=("trim", "efficiency", *selectors)
    )
    seen, items = set(), []
    for case, src in zip(clean, doc["cases"]):
        case.update({k: src[k] for k in ("objectives", "rules", "study")})
        targets = src["objectives"]
        require(isinstance(src["study"], str) and src["study"].strip(), "study", "expected name")
        require(isinstance(targets, dict) and targets, "objectives", "missing objectives")
        require(isinstance(src["rules"], list) and src["rules"], "rules", "missing rules")
        for name, terms in targets.items():
            require(
                name.strip()
                and isinstance(terms, dict)
                and set(terms) == {s["id"] for s in case["requests"]},
                name,
                "expected one budget per request",
            )
            for r, v in terms.items():
                fields(v, r, ("first_budget_us", "period_us"), {})
                for k, n in v.items():
                    integer(n, r + "." + k, 1)
        variants = [("ar_single", None)] + [(p, b) for p in case["policies"] for b in case["budgets"]]
        for model in case["models"]:
            for objective in targets:
                for policy, budget in variants:
                    for spec in src["rules"]:
                        cap = None
                        rule = spec
                        if isinstance(spec, dict):
                            cap = fields(spec, "rule", ("cap",), {})["cap"]
                            integer(cap, "cap", 1)
                            require(cap <= case["m"], "cap", "out of range")
                            if cap == case["m"]:
                                rule, cap = "fill", None
                            else:
                                rule = "cap"
                        else:
                            require(
                                rule in ("deadline", "first_only", "fill", "split", "split_guard"),
                                "rule",
                                "unknown rule",
                            )
                        stem = "-".join([case["id"], model["id"], policy])
                        key = (
                            stem
                            + (f"-B{budget}" if budget else "")
                            + "#"
                            + objective
                            + "@"
                            + rule
                            + str(cap or "")
                        )
                        require(key not in seen, key, "duplicate identity")
                        seen.add(key)
                        tag = dict(
                            study=case["study"],
                            flow=case["id"],
                            objective=objective,
                            model=model["id"],
                            policy=policy,
                            m=case["m"],
                            B=budget,
                            rule=rule,
                            cap=cap,
                            case_id=key,
                        )
                        items.append((tag, case, model))
    return dict(version=3, cases=clean), items


def check(config, directory):
    raw = config.read_bytes()
    doc, items = inputs(raw)
    if encoded(doc) != encoded(decode((directory / "effective.json").read_bytes())):
        raise ValueError("effective.json external plan")
    data, jobs, notices = {}, [], []
    events = 0
    with (directory / "events.jsonl").open(encoding="utf8") as f:
        groups = groupby(map(decode, f), lambda e: e["case_id"])
        for tag, case, model in items:
            key, block = next(groups, (None, ()))
            if key != tag["case_id"]:
                raise ValueError(f"trial expected {tag['case_id']} found {key}")
            stream = list(block)
            events += len(stream)
            data[key], calls, arrived = expected(tag, case, model, stream)
            data[key]["event_count"] = len(stream)
            jobs.extend(calls)
            notices.append(arrived)
        if next(groups, None):
            raise ValueError("extra trial")
    compare_lines(directory, "registrations", jobs)
    compare_lines(directory, "arrivals", notices)
    cross = evaluate(items, data)
    counts = {}
    for name in SCHEMA:
        rows = cross[name] if name in cross else [r for trial in data.values() for r in trial[name]]
        verify(directory, name, rows, SCHEMA, INDEX)
        counts[name] = len(rows)
    names = [name + ".csv" for name in SCHEMA] + [
        "events.jsonl",
        "registrations.jsonl",
        "arrivals.jsonl",
        "effective.json",
    ]
    meta = decode((directory / "manifest.json").read_bytes())
    facts = dict(
        trials=len(items),
        events=events,
        registrations=len(jobs),
        counts=counts,
        protocol="online-3",
        source="synthetic",
        time_unit="us",
        input_sha256=sha256(raw).hexdigest(),
        sha256={name: sha256((directory / name).read_bytes()).hexdigest() for name in names},
    )
    for field, value in facts.items():
        if encoded(meta.get(field)) != encoded(value):
            raise ValueError(f"manifest.json {field}")
    print(
        f"Verified {len(data)} trials, {events} events, {len(jobs)} jobs, "
        f"{len(counts)} tables and {sum(counts.values())} rows"
    )
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--config", required=True, type=Path)
    args = cli.parse_args()
    try:
        check(args.config, args.directory)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        cli.error(str(exc))
