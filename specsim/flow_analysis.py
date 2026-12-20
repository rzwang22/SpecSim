"""Offline comparisons. Condition identities come from the factorial input, never a name split."""

from .batch_stats import encode

METRICS = ("e2e_us_mean", "e2e_us_p95", "late_wait_us", "late_ttft_us")
AR = "ar_single"
BASE = "group model B policy case_id"
COLUMNS = {
    "members": (
        BASE + " status covered drain_us active_span_us rank ar_reused service_duplicate_of "
        "late_n e2e_us_mean e2e_us_p95 late_wait_us late_ttft_us"
    ).split(),
    "pairs": (BASE + " reference reference_id reason span_delta_us drain_delta_us speedup").split()
    + [k + "_delta" for k in METRICS],
    "counts": (BASE + " reference reference_id offered_n valid_n common_n all_six_n").split()
    + [k + suffix for k in METRICS for suffix in ("_n", "_common_n")],
    "best": (BASE + " best_budgets best_trim_us vs_best_us").split(),
}


def observation(events):
    """Match the full visible input/output and detect duplicate service traces."""
    arrival, finished, admitted, first, work = {}, {}, {}, {}, []
    for e in events:
        r, t = e["request_id"], e["t_us"]
        if e["event"] == "arrival":
            arrival[r] = (t, e["limit"])
        elif e["event"] == "stop":
            finished[r] = (t, e["prefix"], e["reason"])
        elif e["event"] == "admit":
            admitted[r] = t
        elif e["event"] == "commit":
            first.setdefault(r, t)
        elif e["event"] == "start":
            s = e.get("execution", {})
            work.append((t, e["stage"], tuple(e["members"]), e["duration_us"], s.get("L"), s.get("P")))
    begin = min((a for a, n in arrival.values() if n), default=0)
    late = [r for r, (a, n) in arrival.items() if n and a > begin]

    def mean(stamps):
        if late and all(r in stamps for r in late):
            return sum(stamps[r] - arrival[r][0] for r in late) / len(late)

    identity = tuple((r, a, n, finished[r][1]) for r, (a, n) in arrival.items())
    signature = (identity, tuple(work), tuple(sorted(finished.items())))
    return identity, signature, dict(late_n=len(late), late_wait_us=mean(admitted), late_ttft_us=mean(first))


def analyze(cases, streams, totals):
    result = {k: [] for k in COLUMNS}
    seen, details = {}, {}
    for key, stream in streams.items():
        identity, signature, extra = observation(stream)
        original = seen.setdefault(signature, key)
        details[key] = (identity, original if original != key else None, extra)
    for case in cases:
        for model in case["models"]:
            prefix = f"{case['id']}-{model['id']}-"
            policies = case["policies"]
            trim = {b: prefix + f"trim-B{b}" for b in case["budgets"]} if "trim" in policies else {}
            feasible = {
                b: totals[key]["active_span_us"]
                for b, key in trim.items()
                if totals[key]["status"] == "complete"
            }
            best = min(feasible.values(), default=None)
            winners = [b for b, v in feasible.items() if v == best]
            for i, b in enumerate(case["budgets"]):
                context = dict(group=case["id"], model=model["id"], B=b)
                ids = {AR: prefix + AR, **{p: prefix + p + f"-B{b}" for p in policies}}
                rows = {}
                for p, key in ids.items():
                    total = totals[key]
                    _, duplicate, extra = details[key]
                    rows[p] = dict(
                        **context,
                        policy=p,
                        case_id=key,
                        ar_reused=p == AR and i > 0,
                        service_duplicate_of=duplicate,
                        **extra,
                        **{
                            k: total[k]
                            for k in (
                                "status",
                                "covered",
                                "drain_us",
                                "active_span_us",
                                "e2e_us_mean",
                                "e2e_us_p95",
                            )
                        },
                    )
                common = (
                    all(r["status"] == "complete" for r in rows.values())
                    and len({details[k][0] for k in ids.values()}) == 1
                )
                for who, row in rows.items():
                    row["rank"] = (
                        1 + sum(r["active_span_us"] < row["active_span_us"] for r in rows.values())
                        if common
                        else None
                    )
                    result["members"].append(row)
                    if who == AR:
                        continue
                    if who == "efficiency" and trim:
                        comparable = (
                            row["status"] == "complete"
                            and winners
                            and all(details[trim[w]][0] == details[ids[who]][0] for w in winners)
                        )
                        result["best"].append(
                            dict(
                                **context,
                                policy=who,
                                case_id=ids[who],
                                best_budgets=encode(winners),
                                best_trim_us=best,
                                vs_best_us=row["active_span_us"] - best if comparable else None,
                            )
                        )
                    for ref in (AR, {"efficiency": "trim", "trim": "global"}.get(who)):
                        if ref not in rows:
                            continue
                        base = rows[ref]
                        key = dict(
                            **context, policy=who, case_id=ids[who], reference=ref, reference_id=ids[ref]
                        )
                        why = [
                            side + "_" + item["status"]
                            for side, item in (("policy", row), ("reference", base))
                            if item["status"] != "complete"
                        ]
                        if not why and details[ids[who]][0] != details[ids[ref]][0]:
                            why.append("different_flow_or_output")
                        pair = dict(
                            **key,
                            reason="|".join(why),
                            span_delta_us=None if why else row["active_span_us"] - base["active_span_us"],
                            drain_delta_us=None if why else row["drain_us"] - base["drain_us"],
                            speedup=None if why else base["active_span_us"] / row["active_span_us"],
                        )
                        counts = dict(
                            **key,
                            offered_n=1,
                            valid_n=int(not why),
                            common_n=int(common),
                            all_six_n=int(common and len(rows) == 6),
                        )
                        for k in METRICS:
                            ok = not why and row[k] is not None and base[k] is not None
                            pair[k + "_delta"] = row[k] - base[k] if ok else None
                            counts[k + "_n"] = int(ok)
                            counts[k + "_common_n"] = int(
                                common and all(r[k] is not None for r in rows.values())
                            )
                        result["pairs"].append(pair)
                        result["counts"].append(counts)
    return result
