"""E006 ledgers. Validate the complete causal stream before writing any file."""
from itertools import groupby

from .batch_stats import check, encode, mean_completion
from .budget_tables import FIELDS, project
from .publication import write_csv

CHARGES = ("L", "P", "H", "V_base_us", "V_rows_us", "V_padding_us", "V_penalty_us")
DETAIL = CHARGES + ("V_method", "V_bucket", "V_fallback", "n", "member_rows", "tariff")
COLUMNS = dict(FIELDS, works=FIELDS["works"] + DETAIL, steps=FIELDS["steps"] + DETAIL)


def charge(execution):
    """The row fee already includes padding. V_padding_us is its attributable part."""
    e = execution
    return dict(L=e["L"], P=e["P"], H=e["H"], V_base_us=e["base_us"],
                V_rows_us=e["rows_us"], V_padding_us=e["H"] * e["tariff"].get("b", 0),
                V_penalty_us=e["penalty_us"], V_method=e["method"], V_bucket=e["bucket"],
                V_fallback=e["fallback"], n=e["n"], member_rows=encode(e["member_rows"]),
                tariff=encode(e["tariff"]))


def trial(events, *, audit=None):
    data = project(events, audit=audit)
    settings = events[0]
    rate = settings["costs"]["V"]
    check(isinstance(rate, dict) and settings["mode"] in ("single", "ar_single"),
          "expected a priced single batch")
    starts = {e["work_id"]: e["execution"] for e in events
              if e["event"] == "start" and e["stage"] == "V"}
    by_step = {}
    for w in data["works"]:
        if w["stage"] == "V":
            detail = charge(starts[w["work_id"]])
            w.update(detail)
            by_step[w["step"]] = detail
    for step in data["steps"]:
        if step["step"] in by_step:
            step.update(by_step[step["step"]])
    total, = data["summary"]
    total.update(tariff=encode(rate), mean_completion_us=mean_completion(data["requests"], total["covered"]),
                 V_fallbacks=sum(row["V_fallback"] for row in by_step.values()))
    total.update({k: sum(row[k] for row in by_step.values()) for k in CHARGES})
    check(total["rows"] == total["L"] == total["P"] - total["H"], "verification shape ledger")
    check(total["V_busy_us"] == total["V_base_us"] + total["V_rows_us"] + total["V_penalty_us"],
          "verification charges")
    check(total["drain_us"] == total.get("idle_us", 0) + sum(total[s+"_busy_us"] for s in "DVXY"), "single-batch drain")
    return data


def tables(events):
    """Priced ar_single or priced single with both batch_budget and policy.

    Use batch_stats.replay for a static single batch with a shape tariff.
    """
    seen = set()
    out = {k: [] for k in (*COLUMNS, "summary")}
    try:
        for name, stream in groupby(events, lambda e: e["case_id"]):
            check(isinstance(name, str) and name.strip() and name not in seen, "invalid trial ID")
            seen.add(name)
            for key, rows in trial(list(stream)).items():
                out[key].extend(rows)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"invalid trial data: {exc}") from exc
    check(seen, "no trials")
    return out


def export(directory, data):
    directory.mkdir(parents=True, exist_ok=False)
    for name, rows in data.items():
        columns = COLUMNS[name] if name != "summary" else list(rows[0])
        write_csv(directory / f"{name}.csv", rows, columns)
