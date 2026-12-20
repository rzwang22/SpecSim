"""Compare archived evidence with the input-only oracle, using only the standard library."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.E006.reference import check_stream
from experiments.E006.ledger import check_ledger, read_table
from specsim.experiment_config import decode, load_cases

CSV = ("works", "steps", "requests", "summary", "allocations", "candidates")
LOGS = ("events", "registrations", "comparisons")


def require(ok, field):
    if not ok:
        raise ValueError(f"inconsistent E006 {field}")


def same(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def check(config, directory, manifest="manifest.json", *, extra_policies=(), oracle=check_stream):
    raw = config.read_bytes()
    cases = load_cases(raw, shaped=True, extra_policies=extra_policies)
    meta = decode((directory / manifest).read_bytes())
    paths = ["effective.json"] + [f"{k}.csv" for k in CSV] + [f"{k}.jsonl" for k in LOGS]
    require(meta["input_sha256"] == sha256(raw).hexdigest(), "input digest")
    require(meta["sha256"] == {p: sha256((directory / p).read_bytes()).hexdigest() for p in paths},
            "file digest")
    effective = decode((directory / "effective.json").read_bytes())
    require(same(effective, dict(version=1, unit="us", cases=cases)), "effective parameters")
    require(meta.get("time_unit") == "us", "manifest time_unit")
    tables = {}
    for name in (*CSV, *LOGS):
        groups = tables[name] = defaultdict(list)
        ext = "csv" if name in CSV else "jsonl"
        path = directory / f"{name}.{ext}"
        if name in CSV:
            for row in read_table(name, path):
                groups[row["case_id"]].append(row)
        else:
            with path.open(encoding="utf-8") as f:
                for row in map(decode, f):
                    groups[row["case_id"]].append(row)
        count = meta["counts"][name] if name in CSV else meta[name]
        require(type(count) is int and sum(map(len, groups.values())) == count, f"{name} count")
    ids, pairs, registrations = [], [], []
    for case in cases:
        for model in case["models"]:
            group = f"{case['id']}-{model['id']}"
            rate = {k: v for k, v in model.items() if k != "id"}
            variants = [("ar_single", None)] + [(p, b) for p in case["policies"] for b in case["budgets"]]
            for policy, budget in variants:
                key = group + "-" + policy + ("" if budget is None else f"-B{budget}")
                ids.append(key)
                stream = tables["events"].get(key)
                require(stream and stream[0]["case_id"] == key, f"missing trial {key}")
                require(stream[0]["resources"] == dict(D="draft", V="verify", X="link", Y="link"),
                        "resource map")
                ref = oracle(case, policy, budget, rate, stream)
                check_ledger(key, ref, tables, rate, case, policy, budget, stream)
                for i, (step, stage, t, _, _) in enumerate(ref["works"], 1):
                    registrations.append(dict(case_id=key, seq=i, work_id=ref["work_ids"][i-1],
                                              t_us=t, stage=stage))
                if budget is None:
                    control, ar = key, ref
                    continue
                covered = ref["covered"] and ar["covered"]
                t, t0 = ref["drain_us"], ar["drain_us"]
                if covered:
                    require(all(row["output"] == ar["requests"][rid]["output"]
                                for rid, row in ref["requests"].items()), "AR equivalence")
                pairs.append(dict(case_id=key, control_id=control, covered=covered,
                                  speedup=t0/t if covered and t and t0 else None,
                                  delta_us=t-t0 if covered else None))
    for name in CSV:
        unknown = set(tables[name]).difference(ids)
        require(not unknown, f"{name} unexpected case_id keys {sorted(unknown)!r}")
    require(ids == list(tables["events"]) == list(tables["summary"])
            and len(ids) == meta["trials"], "trial set")
    for name, expected in (("comparisons", pairs), ("registrations", registrations)):
        require(same(expected, [r for rows in tables[name].values() for r in rows]), name)
    print(f"Input oracle matched {len(ids)} trials, {len(registrations)} jobs, {len(pairs)} comparisons")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=Path("experiments/E006/cases.json"))
    parser.add_argument("--manifest", default="manifest.json")
    args = parser.parse_args()
    check(args.config, args.directory, args.manifest)
