"""Join the verified six ledgers by the explicit factorial design. Standard library only."""
import argparse
from collections import defaultdict
import csv
from io import StringIO
import json
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def write(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        # CR and LF must both trigger quoting. Only change the record delimiter.
        buf = StringIO(newline="")
        fields = list(rows[0])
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


def contrast(config, directory):
    by_trial, stops = defaultdict(list), defaultdict(list)
    with (directory / "events.jsonl").open(encoding="utf-8") as f:
        for e in map(json.loads, f):
            by_trial[e["case_id"]].append(e)
            if e["event"] == "stop":
                stops[e["case_id"]].append(e["t_us"])
    with (directory / "summary.csv").open(encoding="utf-8", newline="") as f:
        totals = {row["case_id"]: row for row in csv.DictReader(f)}
    first_control, pairs = {}, []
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
                raw, trim, chosen = (ids[p] for p in ("global", "trim", "efficiency"))
                require(invariants(by_trial[raw]) == invariants(by_trial[trim]), f"{trim} semantic drift")
                for field in ("steps", "D_calls", "D_busy_us", "output_tokens"):
                    require(totals[raw][field] == totals[trim][field], f"{trim} drift in {field}")
                observed = totals[chosen]
                times = {p: int(totals[k]["drain_us"]) for p, k in ids.items()}
                times["ar"] = int(totals[control]["drain_us"])
                ok = all(totals[k]["covered"] == "True" for k in (raw, trim, chosen, control))
                status = "gap" if not ok else "zero" if not all(times.values()) else "complete"
                complete = status == "complete"
                active = [e["analysis"] for e in by_trial[chosen] if e["event"] == "select"]
                pairs.append(dict(
                    case_id=chosen, group=case["id"], model=model["id"], B=b, control_id=control,
                    ar_reused=i > 0, ar_duplicate_of=original if original != control else None,
                    status=status, **{p+"_us": t for p,t in times.items()},
                    trim_vs_global_us=times["trim"]-times["global"] if complete else None,
                    vs_trim_us=times["efficiency"]-times["trim"] if complete else None,
                    vs_ar_us=times["efficiency"]-times["ar"] if complete else None,
                    clipped=sum(len(a["clipped"]) for a in active),
                    declined=sum(len(a["quotes"])-1-a["chosen"] for a in active),
                    latest_stop_us=max(stops[chosen], default=None),
                    **{k: observed[k] for k in ("mean_completion_us", "drain_us", "accepted",
                        "output_tokens", "L", "P", "H", "idle", "D_busy_us", "V_busy_us",
                        "V_fallbacks", "V_penalty_us", "X_busy_us", "Y_busy_us")}))
    write(directory / "contrasts.csv", pairs)
    write(directory / "quotes.csv", list(price_rows(by_trial)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=Path("experiments/E007/cases.json"))
    args = parser.parse_args()
    contrast(args.config, args.directory)
