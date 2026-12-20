"""Standard-library post-export verification. No online strategy or exporter imports."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.E006.check import check as verify
from experiments.E007.check import PRICED, check_stream
from experiments.E007.analysis_reference import COLUMNS, KEYS, expected
from experiments.E007.counterfactual import search
from specsim.experiment_config import decode, load_cases

DEFAULT_PLAN = ROOT / "experiments/E007-R1/hindsight.json"


def fail(file, key, column, message):
    raise ValueError(f"{file} key {key!r} column {column} {message}")


def check_csv(path, records):
    file = path.name
    header = COLUMNS[file].split()
    key_names = KEYS[file].split()
    positions = [header.index(column) for column in key_names]

    def identity(row):
        return tuple(row[p] for p in positions)

    wanted = {}
    for record in records:
        row = ["" if v is None else str(v) for v in record]
        if len(row) != len(header) or identity(row) in wanted:
            raise ValueError(f"ambiguous input or reference width in {file}")
        wanted[identity(row)] = row
    seen = set()
    line = 1
    try:
        with path.open(encoding="utf-8", newline="") as f:
            reader = csv.reader(f, strict=True)
            names = next(reader, [])
            if names != header:
                fail(file, "header", "header", f"expected {header!r}, found {names!r}")
            for line, row in enumerate(reader, 2):
                if len(row) != len(header):
                    fail(file, f"record {line}", "width", f"expected {len(header)}, found {len(row)}")
                key = identity(row)
                if key in seen:
                    fail(file, key, KEYS[file], "duplicate")
                if key not in wanted:
                    fail(file, key, KEYS[file], "extra")
                seen.add(key)
                for name, got, want in zip(header, row, wanted[key], strict=True):
                    if got != want:
                        fail(file, key, name, f"expected {want!r}, found {got!r}")
    except (csv.Error, UnicodeError, OSError) as exc:
        fail(file, f"record {line}", "format", f"missing or unreadable ({type(exc).__name__})")
    for key in wanted:
        if key not in seen:
            fail(file, key, KEYS[file], "missing")
    return len(seen)


def nested(file, key, column, got, want):
    """Retain types. In particular, true is not a valid replacement for integer 1."""
    if type(got) is not type(want):
        fail(file, key, column, f"expected {type(want).__name__}, found {type(got).__name__}")
    if isinstance(want, dict):
        if got.keys() != want.keys():
            fail(file, key, column, f"missing or extra fields {sorted(got.keys() ^ want.keys())}")
        for k in want:
            nested(file, key, f"{column}.{k}", got[k], want[k])
    elif isinstance(want, list):
        if len(got) != len(want):
            fail(file, key, column, f"expected {len(want)} items, found {len(got)}")
        for i, (a, b) in enumerate(zip(got, want, strict=True)):
            nested(file, key, f"{column}[{i}]", a, b)
    elif got != want:
        fail(file, key, column, f"expected {want!r}, found {got!r}")


def history_key(file, pos, row):
    if (not isinstance(row, dict) or not isinstance(row.get("case"), str)
            or not isinstance(row.get("model"), str) or type(row.get("budget")) is not int):
        fail(file, pos, "case model budget", "invalid key")
    return row["case"], row["model"], row["budget"]


def check_paths(path, cases, plan, refs):
    file = path.name
    if plan is None and not path.exists():
        print("hindsight skipped (no plan requested and no file present)")
        return 0
    plan = plan or DEFAULT_PLAN
    requests = decode(plan.read_bytes())
    if not isinstance(requests, list) or not requests:
        fail(plan.name, "plan", "entries", "expected nonempty list")
    lookup = {(c["id"], m["id"], b): (c, m)
              for c in cases for m in c["models"] for b in c["budgets"]}
    wanted = {}
    for i, entry in enumerate(requests):
        key = history_key(plan.name, i, entry)
        if len(entry) != 3 or key not in lookup or key in wanted:
            fail(plan.name, key, "case model budget", "unknown or duplicate specification")
        case, model = lookup[key]
        try:
            target = search(case, model, key[2])
        except ValueError as exc:
            fail(file, key, "states", str(exc))
        if "efficiency" in case["policies"]:
            trial = refs[f"{key[0]}-{key[1]}-efficiency-B{key[2]}"]
            actions = [len(picks) for _, _, picks, _ in trial["records"].get("select", [])]
            nested(file, key, "local_ks", actions, target["local_ks"])
            nested(file, key, "local_us", trial["drain_us"], target["local_us"])
        wanted[key] = target
    seen = set()
    try:
        with path.open(encoding="utf-8") as f:
            for line, raw in enumerate(f, 1):
                try:
                    data = decode(raw)
                except ValueError as exc:
                    fail(file, line, "json", str(exc))
                key = history_key(file, line, data)
                if key in seen:
                    fail(file, key, "case model budget", "duplicate")
                if key not in wanted:
                    fail(file, key, "case model budget", "extra")
                seen.add(key)
                nested(file, key, "history", data, wanted[key])
    except (OSError, UnicodeError) as exc:
        fail(file, "file", "format", f"missing or unreadable ({type(exc).__name__})")
    for key in wanted:
        if key not in seen:
            fail(file, key, "case model budget", "missing")
    return len(seen)


def check(config, directory, manifest="manifest.json", *, supplement=None, plan=None):
    refs, histories = {}, {}

    def collect(case, policy, budget, rate, stream):
        result = check_stream(case, policy, budget, rate, stream)
        key = stream[0]["case_id"]
        if key in refs:
            raise ValueError(f"ambiguous trial {key!r}")
        refs[key] = result
        if policy == "ar_single":
            # Compare complete audited histories, stripping only the enclosing trial name.
            histories[key] = tuple(json.dumps({k: v for k, v in e.items() if k != "case_id"},
                                              sort_keys=True) for e in stream)
        return result

    verify(config, directory, manifest, extra_policies=PRICED, oracle=collect)
    cases = load_cases(config.read_bytes(), shaped=True, extra_policies=PRICED)
    counts = {}
    for name, records in expected(cases, refs, histories).items():
        folder = directory if name in ("quotes.csv", "contrasts.csv") else supplement or directory
        counts[name] = check_csv(folder / name, records)
    counts["hindsight.jsonl"] = check_paths(directory / "hindsight.jsonl", cases, plan, refs)
    print("Analysis matched", ", ".join(f"{n} {name}" for name, n in counts.items()))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=ROOT / "experiments/E007/cases.json")
    parser.add_argument("--manifest", default="manifest.json")
    parser.add_argument("--supplement", type=Path, help="directory for members, pairs and counts only")
    parser.add_argument("--hindsight-plan", type=Path, help="require every specified history")
    args = parser.parse_args()
    try:
        check(args.config, args.directory, args.manifest, supplement=args.supplement, plan=args.hindsight_plan)
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
