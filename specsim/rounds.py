"""Replay one serial decode from its event stream, without policy inputs."""

from .stats import summarize


_COUNTS = ("draft_calls", "verify_calls", "drafted", "accepted", "corrections",
           "bonuses", "ar_tokens", "target_tokens", "output_tokens",
           "draft_busy_us", "verify_busy_us")
_SUPPLEMENTS = {"correction": "corrections", "bonus": "bonuses", "ar": "ar_tokens"}


def summarize_decode(events):
    """Return round increments and a request total. Timestamps are absolute µs."""
    events = list(events)
    replay = summarize(events)
    stop = events[-1]
    if stop["event"] != "stop" or len(replay["outputs"]) != 1:
        raise ValueError("expected one completed decode trace")
    rid, output = next(iter(replay["outputs"].items()))
    identity = dict(case_id=replay["case_id"], request_id=rid)
    rounds = {}
    starts = {}
    for event in events:
        kind, t = event["event"], event["t_us"]
        if kind in ("request", "stop", "retire"):
            continue
        number, key = event["round_id"], event["work_id"]
        if kind == "create" and number not in rounds:
            rounds[number] = dict(**identity, **dict.fromkeys(_COUNTS, 0), round_id=number,
                                  prefix=event["prefix"], created_us=t, draft="", output="",
                                  last_commit_us=None, drain_us=0, stop_reason=None)
        row = rounds[number]
        if kind == "start":
            starts[key] = t
        elif kind == "release":
            # Charge completed calls even if a replay table had no next entry.
            stage = "draft" if event["stage"] == "D" else "verify"
            row[stage + "_calls"] += 1
            row[stage + "_busy_us"] += t - starts.pop(key)
            row["drain_us"] = t
        elif kind == "pending":
            row["drafted"] += 1
            row["draft"] += event["path"][-1]
        elif kind == "accept":
            row["accepted"] += 1
        elif kind == "verdict" and event["extra"]:
            row[_SUPPLEMENTS[event["reason"]]] += 1
            row["target_tokens"] += 1
        elif kind == "commit":
            row["output"] += "".join(event["tokens"])
            row["output_tokens"] += len(event["tokens"])
            row["last_commit_us"] = t

    rows = list(rounds.values())
    if rows:
        rows[-1]["stop_reason"] = stop["reason"]
    for row in rows:
        if row["accepted"] + row["target_tokens"] != row["output_tokens"]:
            raise ValueError(f"inconsistent token counts in round {row['round_id']}")
    total = {field: sum(row[field] for row in rows) for field in _COUNTS}
    total.update(identity, output=output, last_commit_us=replay["last_commit_us"],
                 drain_us=replay["drain_us"], stop_reason=stop["reason"])
    if stop["prefix"] != output or "".join(row["output"] for row in rows) != output:
        raise ValueError("inconsistent final prefix")
    return rows, total
