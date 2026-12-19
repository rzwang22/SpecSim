"""Compare archived evidence with the input-only oracle, using only the standard library."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.E006.reference import check_stream
from specsim.experiment_config import decode, load_cases

CSV = ("works", "steps", "requests", "summary", "allocations", "candidates")
LOGS = ("events", "registrations", "comparisons")


def require(ok, field):
    if not ok:
        raise ValueError(f"inconsistent E006 {field}")


def same(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def cell(value):
    return "" if value is None else str(value)


def check_ledger(key, ref, tables, rate):
    works = tables["works"][key]
    require([(int(w["step"]), w["stage"], int(w["start_us"]), int(w["release_us"]),
              json.loads(w["members"])) for w in works] == ref["works"], "work ledger")
    for w in works:
        require(int(w["duration_us"]) == int(w["release_us"])-int(w["start_us"]), "work charge")
        if w["stage"] != "V":
            require(not any(w[k] for k in ("L", "P", "H", "rows", "tariff")), "non-V shape")
    verifications = [w for w in works if w["stage"] == "V"]
    steps = [s for s in tables["steps"][key] if s["verification"]]
    for v, step, shape in zip(verifications, steps, ref["shapes"], strict=True):
        for row in (step, v):
            require(all(int(row[k]) == shape[k] for k in ("L", "P", "H", "step", "n"))
                    and row["V_bucket"] == cell(shape["bucket"])
                    and row["V_fallback"] == cell(shape["fallback"])
                    and int(row["rows"]) == shape["L"]
                    and json.loads(row["member_rows"]) == shape["member_rows"]
                    and same(json.loads(row["tariff"]), rate), "shape ledger")
        require(v["release_us"] == step["v_done_us"], "verification release")
    rows = tables["requests"][key]
    require([r["request_id"] for r in rows] == list(ref["requests"]), "request order")
    for row in rows:
        expected = ref["requests"][row["request_id"]]
        require(all(row[k] == cell(v) for k, v in expected.items()), f"{key} request ledger")
    total, = tables["summary"][key]
    require(all(total[k] == cell(ref[k]) for k in ("drain_us", "covered", "mean_completion_us")),
            "trial totals")
    for stage in "DVXY":
        durations = [end-start for _, s, start, end, _ in ref["works"] if s == stage]
        require(int(total[stage+"_calls"]) == len(durations)
                and int(total[stage+"_busy_us"]) == sum(durations), "device ledger")
    for col in ("L", "P", "H", "V_base_us", "V_penalty_us", "V_rows_us"):
        require(int(total[col]) == sum(s[col.removeprefix("V_")] for s in ref["shapes"]), col)
    require(int(total["V_padding_us"]) == int(total["H"])*rate.get("b", 0), "padding charge")


def check(config, directory, manifest="manifest.json"):
    raw = config.read_bytes()
    cases = load_cases(raw, shaped=True)
    meta = decode((directory / manifest).read_bytes())
    paths = ["effective.json"] + [f"{k}.csv" for k in CSV] + [f"{k}.jsonl" for k in LOGS]
    require(meta["input_sha256"] == sha256(raw).hexdigest(), "input digest")
    require(meta["sha256"] == {p: sha256((directory / p).read_bytes()).hexdigest() for p in paths},
            "file digest")
    effective = decode((directory / "effective.json").read_bytes())
    require(same(effective, dict(version=1, unit="us", cases=cases)), "effective parameters")
    tables = {}
    for name in (*CSV, *LOGS):
        groups = tables[name] = defaultdict(list)
        ext = "csv" if name in CSV else "jsonl"
        with (directory / f"{name}.{ext}").open(encoding="utf-8") as f:
            for row in csv.DictReader(f) if name in CSV else map(decode, f):
                groups[row["case_id"]].append(row)
        count = meta["counts"][name] if name in CSV else meta[name]
        require(sum(map(len, groups.values())) == count, f"{name} count")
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
                ref = check_stream(case, policy, budget, rate, stream)
                check_ledger(key, ref, tables, rate)
                for i, (step, stage, t, _, _) in enumerate(ref["works"], 1):
                    registrations.append(dict(case_id=key, seq=i, work_id=f"{step}.A.{stage}",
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
