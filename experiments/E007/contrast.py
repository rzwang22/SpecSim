"""Join the verified six ledgers by the explicit factorial design. Standard library only."""
import argparse
from collections import defaultdict
import csv
from io import StringIO
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.E007.check import check
from experiments.E007.eligibility import AR, SD, compare, counts


def require(ok, message):
    if not ok:
        raise ValueError(message)


METRICS = ("mean_completion_us drain_us accepted output_tokens L P H idle D_busy_us V_busy_us "
           "V_fallbacks V_penalty_us X_busy_us Y_busy_us").split()
FIELDS = {
    "contrasts.csv": ("case_id group model B control_id ar_reused ar_duplicate_of status "
                      "round_robin_us global_us progress_us trim_us efficiency_us ar_us "
                      "trim_vs_global_us vs_trim_us vs_ar_us clipped declined latest_stop_us").split() + METRICS,
    "quotes.csv": ("case_id step select_us n B clipped k L P H idle numerator V_us fallback "
                   "penalty_us step_us chosen work_id").split(),
    "members.csv": ("group model B policy case_id covered drain_us D_busy_us V_busy_us "
                    "X_busy_us Y_busy_us status rank").split(),
    "pairs.csv": ("group model B policy case_id reference reference_id status reason delta_us speedup").split(),
    "counts.csv": "scope policy reference total valid gap zero faster tied slower".split(),
}


def publish(directory, tables):
    require(tables.keys() == FIELDS.keys(), "unexpected output set")
    for name, fields in FIELDS.items():
        if os.path.lexists(directory / name):
            raise FileExistsError(directory / name)
        expected = set(fields)
        require(fields and len(fields) == len(expected) and all(fields), f"{name} fields")
        for i, row in enumerate(tables[name], 1):
            require(row.keys() == expected, f"{name} row {i} fields {sorted(row.keys() ^ expected)}")

    with TemporaryDirectory(dir=directory) as temp:
        staged = Path(temp)
        for name in FIELDS:
            write(staged / name, tables[name])
        published = []
        try:
            for name in FIELDS:
                # A rename could replace a file created since the preflight.
                os.link(staged / name, directory / name)
                published.append(name)
        except BaseException:
            for name in reversed(published):
                path = directory / name
                try:
                    if os.path.samestat(path.lstat(), (staged / name).stat()):
                        path.unlink()
                except FileNotFoundError:
                    continue
            raise


def write(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        # CR and LF must both trigger quoting. Only change the record delimiter.
        buf = StringIO(newline="")
        fields = FIELDS.get(path.name) or list(rows[0])
        out = csv.DictWriter(buf, fieldnames=fields)
        for row in [dict(zip(fields, fields)), *rows]:
            out.writerow(row)
            f.write(buf.getvalue().removesuffix("\r\n") + "\n")
            buf.seek(0)
            buf.truncate()


def invariants(events):
    """Discard virtual times, work sizes and token classifications, retain causal round numbers."""
    keys = dict(admit=("request_id", "slot"), draft_read=("request_id", "snapshot", "nodes"),
                commit=("request_id", "tokens", "prefix"), target_read=("request_id", "offset", "token"),
                stop=("request_id", "prefix", "reason"), gap=("request_id", "reason", "offset"))
    return [(e["step"], e["event"], *[e[k] for k in keys[e["event"]]]) for e in events
            if e["event"] in keys]


def price_rows(events):
    for trial, stream in events.items():
        starts = {e["step"]: e for e in stream if e["event"] == "start" and e["stage"] == "V"}
        for choice in stream:
            if choice["event"] != "select" or "analysis" not in choice:
                continue
            a = choice["analysis"]
            step = choice["step"]
            v = starts[step]
            for q in a["quotes"]:
                chosen = q["k"] == a["chosen"]
                if chosen:
                    require(q["V_us"] == v["duration_us"] and all(
                        q[k] == v["execution"][k] for k in ("L", "P", "H", "fallback", "penalty_us")),
                        f"{trial} step {step} dispatch")
                yield dict(case_id=trial, step=step, select_us=choice["t_us"],
                           n=len(choice["allocations"]), B=choice["batch_budget"],
                           clipped=len(a["clipped"]), k=q["k"], L=q["L"], P=q["P"], H=q["H"],
                           idle=choice["batch_budget"]-q["L"], numerator=q.get("numerator"),
                           V_us=q["V_us"], fallback=q["fallback"], penalty_us=q["penalty_us"],
                           step_us=q["step_us"], chosen=chosen, work_id=v["work_id"] if chosen else None)


def contrast(config, directory, manifest="manifest.json"):
    # Bind all IDs to actual trials and check the original AR comparisons,
    # including E006's zero/zero convention, before any derived analysis.
    check(config, directory, manifest)
    by_trial, stops = defaultdict(list), defaultdict(list)
    with (directory / "events.jsonl").open(encoding="utf-8") as f:
        for e in map(json.loads, f):
            by_trial[e["case_id"]].append(e)
            if e["event"] == "stop":
                stops[e["case_id"]].append(e["t_us"])
    with (directory / "summary.csv").open(encoding="utf-8", newline="") as f:
        totals = {row["case_id"]: row for row in csv.DictReader(f)}
    first_control, groups, members, comparisons = {}, [], [], []
    for case in json.loads(config.read_bytes())["cases"]:
        for model in case["models"]:
            group = case["id"] + "-" + model["id"]
            control = group + "-ar_single"
            # After the run only. Same full history under different experiment IDs.
            history = json.dumps([{k: v for k, v in e.items() if k != "case_id"}
                                  for e in by_trial[control]], sort_keys=True)
            original = first_control.setdefault(history, control)
            for i, b in enumerate(case["budgets"]):
                ids = {p: f"{group}-{p}-B{b}" for p in case["policies"]}
                if "global" in ids and "trim" in ids:
                    raw, trim = ids["global"], ids["trim"]
                    require(invariants(by_trial[raw]) == invariants(by_trial[trim]), f"{trim} semantic drift")
                    for field in ("steps", "D_calls", "D_busy_us", "output_tokens"):
                        require(totals[raw][field] == totals[trim][field], f"{trim} drift in {field}")
                chosen = ids.get("efficiency")
                anchor = chosen or next(ids[p] for p in SD if p in ids)
                ids[AR] = control
                condition = dict(group=case["id"], model=model["id"], B=b)
                status, entries, pairs = compare(condition, ids, totals)
                members.extend(entries.values())
                comparisons.extend(pairs.values())
                times = {p: entries[p]["drain_us"] if p in entries else None for p in SD}
                times["ar"] = entries[AR]["drain_us"]
                active = [e["analysis"] for e in by_trial.get(chosen, ()) if e["event"] == "select"]
                row = dict(
                    case_id=anchor, **condition, control_id=control,
                    ar_reused=i > 0, ar_duplicate_of=original if original != control else None,
                    status=status, **{p+"_us": t for p,t in times.items()},
                    trim_vs_global_us=pairs.get(("trim", "global"), {}).get("delta_us"),
                    vs_trim_us=pairs.get(("efficiency", "trim"), {}).get("delta_us"),
                    vs_ar_us=pairs.get(("efficiency", AR), {}).get("delta_us"),
                    clipped=sum(len(a["clipped"]) for a in active) if chosen else None,
                    declined=sum(len(a["quotes"])-1-a["chosen"] for a in active) if chosen else None,
                    latest_stop_us=max(stops.get(chosen, ()), default=None),
                    **{k: totals[chosen][k] if chosen else None for k in METRICS})
                groups.append((row, pairs, set(SD).issubset(entries)))
    publish(directory, {"contrasts.csv": [g for g, _, _ in groups],
                        "quotes.csv": list(price_rows(by_trial)),
                        "members.csv": members, "pairs.csv": comparisons,
                        "counts.csv": list(counts(groups))})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=Path("experiments/E007/cases.json"))
    parser.add_argument("--manifest", default="manifest.json")
    args = parser.parse_args()
    try:
        contrast(args.config, args.directory, args.manifest)
    except (ValueError, OSError, KeyError, IndexError, csv.Error) as exc:
        parser.error(f"analysis export failed ({exc})")
