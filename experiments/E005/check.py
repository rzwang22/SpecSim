"""Offline integrity and input checks for the finite E005 tree/block matrix."""
import argparse
import csv
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from e005_gaps import check_gaps
from e005_reference import reference

FILES = ("events.jsonl", "registrations.jsonl", "works.csv", "steps.csv",
         "requests.csv", "summary.csv", "candidates.csv", "allocations.csv")


def require(ok, detail):
    if not ok:
        raise ValueError(f"inconsistent E005 evidence: {detail}")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check(config, directory, manifest="manifest.json"):
    meta = json.loads((directory / manifest).read_bytes())
    require(meta["input_sha256"] == digest(config), "input digest")
    require(meta["sha256"] == {f: digest(directory / f) for f in FILES}, "stable file digest")
    cases = json.loads(config.read_bytes())["cases"]
    expected = [(c, p) for c in cases for p in [*c["policies"], "ar"]]
    with (directory / "events.jsonl").open() as f:
        events = [json.loads(line) for line in f]
    streams = [(name, list(group)) for name, group in groupby(events, lambda e: e["case_id"])]
    with (directory / "requests.csv").open() as f:
        requests = list(csv.DictReader(f))
    require([name for name, _ in streams] == [f"{c['id']}-{p}" for c, p in expected], "trial order")
    require(len(streams) == meta["trials"] and len(events) == meta["events"], "trace size")
    registrations, complete = [], {}
    for (name, stream), (case, policy) in zip(streams, expected, strict=True):
        specs = case["requests"]
        rows = [r for r in requests if r["case_id"] == name]
        check_gaps(specs, stream, rows)
        settings = stream[0]
        costs = {k.upper(): case.get(k, default) for k, default in zip("dvxy", (2, 5, 0, 0))}
        require(settings["m"] == case["m"] and settings["costs"] == costs, "physical settings")
        starts = [e for e in stream if e["event"] == "start"]
        registrations.extend(dict(case_id=name, seq=i, stage=e["stage"], t_us=e["t_us"],
                                  work_id=e["work_id"]) for i, e in enumerate(starts, 1))
        outputs = {r["request_id"]: r["output"] for r in rows}
        if stream[-1]["covered"]:
            complete.setdefault(case["id"], []).append(outputs)
        if policy == "ar":
            require(settings["mode"] == "ar", "AR control")
            require(all(o == outputs for o in complete.get(case["id"], [])), "AR token mismatch")
            continue
        require(settings["policy"] == policy and settings["batch_budget"] == case["batch_budget"],
                "declared policy or budget")
        for spec, a in zip(specs, (e for e in stream if e["event"] == "arrival"), strict=True):
            require(all(spec[k] == a[k] for k in ("limit", "budget", "goal", "phase_cap", "capacity"))
                    and spec["depth"] == a["max_depth"], "request controls")
        drafts, picks, verdicts, _, _, stops = reference(case, policy)
        require({(e["step"], e["request_id"]): (e["t_us"], e["snapshot"]["prefix"],
                 {n["path"]: n["score"] for n in e["nodes"]})
                 for e in stream if e["event"] == "draft_read"} == drafts, "publication")
        require({e["step"]: [(p["request_id"], p["path"], p["phase"]) for p in e["picks"]]
                 for e in stream if e["event"] == "select"} == picks, "ordered decision")
        require({(e["step"], e["request_id"]): (e["t_us"], e["branch_id"], e["matched"],
                 e["extra"], e["reason"]) for e in stream if e["event"] == "verdict"} == verdicts,
                "root-to-leaf verification")
        require({r["request_id"]: (int(r["stop_us"]), r["output"], r["stop_reason"])
                 for r in rows} == stops, "request completion")
    with (directory / "registrations.jsonl").open() as f:
        require(registrations == [json.loads(line) for line in f], "physical process registration")
    require(len(registrations) == meta["registrations"], "registration count")
    print(f"{len(streams)} trials, {len(events)} events, {len(registrations)} registrations verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--manifest", default="manifest.json")
    args = parser.parse_args()
    check(Path("experiments/E005/cases.json"), args.directory, args.manifest)
