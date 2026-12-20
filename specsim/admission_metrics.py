"""Single-stream projections of validated online-2 callbacks, in virtual microseconds."""

from collections import Counter, defaultdict
from itertools import groupby

from .admission_replay import replay
from .batch_stats import check, encode
from .flow_replay import TABLES

ROOT = "L P fallback penalty_us V_us G".split()
DECISION = "case_id decision_id next_step t_us rule cap r q u lower a".split()
TABLES2 = dict(
    TABLES,
    decisions=DECISION
    + (
        " slots_before queue prior counts admitted deferred n k L P sync_us "
        "observed_us current_us later_us J error_us comparable quotes"
    ).split(),
    admission_quotes="case_id decision_id a eligible chosen J".split()
    + [s + "_" + k for s in ("current", "later") for k in ROOT],
    admission_requests=(
        "case_id request_id arrival_us first_eligible_us admit_us deferred_count deferred_us "
        "ordinary_us censored_wait_us first_commit_us stop_us completed max_commit_gap_us"
    ).split(),
)


def project(log, *, audit=replay):
    rows = audit(log)
    decisions, quotes, people = [], [], []
    first, counts, held = {}, Counter(), Counter()
    end = log[-1]["t_us"]
    gaps = defaultdict(list)
    for token in rows["tokens"]:
        if token["commit_gap_us"] is not None:
            gaps[token["request_id"]].append(token["commit_gap_us"])
    for d, step in zip((e for e in log if e["event"] == "decision"), rows["steps"], strict=True):
        elapsed = (step["sync_us"] if step["sync_us"] is not None else end) - d["t_us"]
        for rid in d["queue"][: d["u"]]:
            first.setdefault(rid, d["t_us"])
        for rid in d["deferred"]:
            counts[rid] += 1
            held[rid] += elapsed
        key = dict(case_id=d["case_id"], decision_id=d["decision_id"])
        current = later = price = None
        for offer in d["offers"]:
            chosen = d["a"] == offer["a"]
            if chosen:
                current, later, price = offer["current"]["G"], offer["later"]["G"], offer["J"]
            quotes.append(
                dict(
                    **key,
                    a=offer["a"],
                    eligible=offer["eligible"],
                    chosen=chosen,
                    J=offer["J"],
                    **{s + "_" + k: offer[s][k] for s in ("current", "later") for k in ROOT},
                )
            )
        ok = current is not None and step["sync_us"] is not None
        decisions.append(
            dict(
                **{k: d[k] for k in DECISION},
                **{
                    k: encode(d[k])
                    for k in ("slots_before", "queue", "prior", "counts", "admitted", "deferred")
                },
                n=d["r"] + d["a"],
                k=step["selected"],
                L=step.get("L"),
                P=step.get("P"),
                sync_us=step["sync_us"],
                observed_us=elapsed,
                current_us=current,
                later_us=later,
                J=price,
                comparable=ok,
                error_us=elapsed - current if ok else None,
                quotes=len(d["offers"]),
            )
        )
    for row in rows["requests"]:
        r = row["request_id"]
        wait = row["wait_us"] if row["admit_us"] is not None else row["censored_wait_us"]
        check(held[r] <= (wait or 0), f"request {r!r} negative ordinary wait")
        people.append(
            dict(
                **{
                    key: row[key]
                    for key in (
                        "case_id",
                        "request_id",
                        "arrival_us",
                        "admit_us",
                        "censored_wait_us",
                        "first_commit_us",
                        "stop_us",
                        "completed",
                    )
                },
                first_eligible_us=first.get(r),
                deferred_count=counts[r],
                deferred_us=held[r],
                ordinary_us=None if wait is None else wait - held[r],
                max_commit_gap_us=max(gaps[r], default=None),
            )
        )
    check(
        sum(p["deferred_us"] + (p["ordinary_us"] or 0) for p in people)
        == rows["summary"][0]["queue_area_us"],
        "waiting attribution",
    )
    rows.update(decisions=decisions, admission_quotes=quotes, admission_requests=people)
    return rows


def tables(events):
    result = {name: [] for name in TABLES2}
    seen = set()
    for key, block in groupby(events, lambda row: row["case_id"]):
        check(key not in seen, f"duplicate trial {key!r}")
        seen.add(key)
        for name, records in project(list(block)).items():
            result[name].extend(records)
    check(seen, "empty evidence")
    return result
