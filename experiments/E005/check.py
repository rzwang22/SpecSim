"""Offline integrity and input checks for the finite E005 single-batch matrix."""
import argparse
import csv
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from specsim.experiment_config import load_cases
from e005_gaps import check_gaps
from e005_reference import EOS, Tree, decide, match, published
from experiments.E006.work_ids import check_work_ids

FILES = ("events.jsonl", "registrations.jsonl", "works.csv", "steps.csv",
         "requests.csv", "summary.csv", "candidates.csv", "allocations.csv")


def require(ok, detail):
    if not ok:
        raise ValueError(f"inconsistent E005 evidence: {detail}")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def publication(spec, root):
    """Adapt the other E005 sources to the independent tree/block oracle."""
    method = spec["method"]
    if method in ("block", "tree"):
        return published(spec, root)
    if method == "step":  # depth one, including an empty or absent draft
        return published(dict(spec, method="block"), root)
    if method == "modulo":
        text = ("a", "bc", "")[len(root) % 3]
    else:
        require(method == "ngram", "draft method")
        history = spec["prompt"] + root
        # The most recent earlier bigram must have at least one intervening token.
        starts = [i for i in range(len(history)-4) if history[i:i+2] == history[-2:]]
        text = history[starts[-1]+2:-2][:3] if starts else ""
    depth = min(spec["depth"], spec["limit"] - len(root))
    prefix, eos, _ = text[:depth].partition(EOS)
    paths = [root + text[:i] for i in range(1, len(prefix + eos) + 1)]
    return published(dict(spec, method="tree", drafts={root: paths}), root)


def reference(case, policy):
    """Input-only checkpoints at the declared D, X, V, Y rates."""
    specs = {s["id"]: s for s in case["requests"]}
    roots = {rid: "" for rid in specs}
    stops = {r: (0, "", "limit") for r, s in specs.items() if not s["limit"]}
    drafts, decisions, verdicts = {}, {}, {}
    now = 0
    for step in range(1, 1 + sum(s["limit"] for s in specs.values())):
        active = [r for r in specs if r not in stops][:case["m"]]
        if not active:
            break
        now += case["d"]
        trees, gaps = [], {}
        for r in active:
            s = specs[r]
            scores, missing = publication(s, roots[r])
            drafts[step, r] = (now, roots[r], scores)
            if missing is not None:
                gaps[r] = "draft_uncovered"
            trees.append(Tree(r, roots[r], scores, s["budget"], s["goal"], s["phase_cap"]))
        if not gaps:
            picks = decisions[step] = decide(trees, case["batch_budget"], policy)
            now += case["x"] + case["v"] + case["y"]
            for r in active:
                paths = [p for who, p, _ in picks if who == r]
                matched, extra, reason = match(specs[r], roots[r], paths)
                verdicts[step, r] = (now - case["y"], roots[r], matched, extra, reason)
                output = roots[r] = (matched[-1] if matched else roots[r]) + extra
                if reason == "target_uncovered":
                    gaps[r] = reason
                elif output.endswith(EOS) or len(output) == specs[r]["limit"]:
                    stops[r] = (now, output, "eos" if output.endswith(EOS) else "limit")
        if gaps:
            for r in specs.keys() - stops.keys():
                stops[r] = (now, roots[r], gaps.get(r, "scenario_uncovered"))
            break
    require(stops.keys() == specs.keys(), "reference did not terminate")
    return drafts, decisions, verdicts, stops


def check(config, directory, manifest="manifest.json"):
    raw = config.read_bytes()
    cases = load_cases(raw)
    meta = json.loads((directory / manifest).read_bytes())
    require(meta["input_sha256"] == sha256(raw).hexdigest(), "input digest")
    require(meta["sha256"] == {f: digest(directory / f) for f in FILES}, "stable file digest")
    expected = [(c, p) for c in cases for p in [*c["policies"], "ar"]]
    with (directory / "events.jsonl").open(encoding="utf-8") as f:
        events = [json.loads(line) for line in f]
    streams = [(name, list(group)) for name, group in groupby(events, lambda e: e["case_id"])]
    with (directory / "requests.csv").open(encoding="utf-8", newline="") as f:
        requests = list(csv.DictReader(f))
    require([name for name, _ in streams] == [f"{c['id']}-{p}" for c, p in expected], "trial order")
    require(len(streams) == meta["trials"] and len(events) == meta["events"], "trace size")
    registrations, complete = [], {}
    for (name, stream), (case, policy) in zip(streams, expected, strict=True):
        check_work_ids(stream)
        specs = case["requests"]
        rows = [r for r in requests if r["case_id"] == name]
        check_gaps(specs, stream, rows)
        settings = stream[0]
        costs = {k.upper(): case[k] for k in "dvxy"}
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
        require(settings["mode"] == "single" and settings["policy"] == policy
                and settings["batch_budget"] == case["batch_budget"],
                "declared policy or budget")
        for spec, a in zip(specs, (e for e in stream if e["event"] == "arrival"), strict=True):
            require(spec["id"] == a["request_id"] and all(spec[k] == a[k] for k in
                    ("limit", "budget", "goal", "phase_cap", "capacity", "prompt"))
                    and spec["depth"] == a["max_depth"], "request controls")
        drafts, picks, verdicts, stops = reference(case, policy)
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
    with (directory / "registrations.jsonl").open(encoding="utf-8") as f:
        require(registrations == [json.loads(line) for line in f], "physical process registration")
    require(len(registrations) == meta["registrations"], "registration count")
    print(f"{len(streams)} trials, {len(events)} events, {len(registrations)} registrations verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=Path("experiments/E005/cases.json"))
    parser.add_argument("--manifest", default="manifest.json")
    args = parser.parse_args()
    check(args.config, args.directory, args.manifest)
