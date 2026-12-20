"""Independent reconstruction of experiment identities, denominators and effects."""

from collections import defaultdict

AR = "ar_single"
BASE = "study flow objective model m policy B"
STATS = "on_time late false_on_time false_late censored"
HEAD = dict(
    runs=BASE + " rule cap case_id status complete passed eligible drain_us mean_us p95_us max_us "
    "mean_ttft_us max_ttft_us max_wait_us calls offers smaller changed first_change_us " + STATS,
    fixed=BASE + " eligible_caps best_pass most_passed best_drain shortest_us",
    comparisons=BASE
    + " test reference case_id reference_id status reference_status reason valid_n complete "
    "delta_passed rescued lost both_failed both_ok mean_delta p95_delta max_delta drain_delta "
    "best_pass best_drain wait_worse wait_max_delta wait_ids ttft_worse ttft_max_delta ttft_ids "
    "response_worse response_max_delta response_ids",
    impacts="case_id reference_id request_id passed reference_passed saved lost wait_delta ttft_delta "
    "response_delta less_wait_later_ttft",
)
KEY = dict(
    runs="case_id",
    fixed=BASE,
    comparisons=BASE + " test reference",
    impacts="case_id reference_id request_id",
)


def summarize(tag, rows):
    (total,) = rows["summary"]
    positive = [q for q in rows["requests"] if q["limit"] > 0]

    def high(col):
        return max((q[col] for q in positive if q[col] is not None), default=None)

    decisions = rows["decisions"]
    changed = []
    for step in decisions:
        if step["quotes"]:
            prices = {
                o["a"]: o["J"] for o in rows["admission_quotes"] if o["decision_id"] == step["decision_id"]
            }
            best = max(a for a in prices if prices[a] == min(prices.values()))
            if step["a"] != best:
                changed.append(step["t_us"])
    forecasts = [r["outcome"] for r in rows["forecasts"] if r["chosen"]]
    return dict(
        tag,
        status=total["status"],
        passed=rows["slo"][0]["passed"],
        eligible=len(positive),
        drain_us=total["drain_us"],
        mean_us=total["e2e_us_mean"],
        p95_us=total["e2e_us_p95"],
        max_us=high("e2e_us"),
        mean_ttft_us=total["ttft_decode_us_mean"],
        max_ttft_us=high("ttft_decode_us"),
        max_wait_us=high("wait_us"),
        calls=len(decisions),
        offers=len(rows["admission_quotes"]),
        smaller=sum(bool(d["deferred"]) for d in decisions),
        changed=len(changed) if rows["admission_quotes"] else None,
        first_change_us=min(changed, default=None),
        **{k: forecasts.count(k) for k in STATS.split()},
    )


def contrast(where, people, x, y):
    left = x.get("status", "missing")
    right = y.get("status", "missing")
    status = [left, right]
    reason = (
        "missing"
        if "missing" in status
        else "gap"
        if "gap" in status
        else "zero"
        if "zero" in status
        else "ok"
    )
    pair = dict(case_id=x.get("case_id"), reference_id=y.get("case_id"))
    record = dict.fromkeys(HEAD["comparisons"].split())
    record.update(
        where, **pair, status=left, reference_status=right, reason=reason, valid_n=int(reason == "ok")
    )
    effects = []
    if reason == "ok":
        a, b = people[pair["case_id"]], people[pair["reference_id"]]
        if set(a) != set(b):
            raise ValueError(f"{pair} unequal request sets")
        for r, (person, hit) in a.items():
            other, control = b[r]
            for col in ("output", "arrival_us", "stop_reason"):
                if person[col] != other[col]:
                    raise ValueError(f"{pair} request {r} {col}")
            if not person["limit"]:
                continue
            w = person["wait_us"] - other["wait_us"]
            t = person["ttft_decode_us"] - other["ttft_decode_us"]
            effects.append(
                dict(
                    pair,
                    request_id=r,
                    passed=hit,
                    reference_passed=control,
                    saved=hit > control,
                    lost=hit < control,
                    wait_delta=w,
                    ttft_delta=t,
                    response_delta=person["e2e_us"] - other["e2e_us"],
                    less_wait_later_ttft=w < 0 < t,
                )
            )
        for label, flags in [
            ("rescued", (True, False)),
            ("lost", (False, True)),
            ("both_failed", (False, False)),
            ("both_ok", (True, True)),
        ]:
            record[label] = [
                q["request_id"] for q in effects if (q["passed"], q["reference_passed"]) == flags
            ]
        record["delta_passed"] = len(record["rescued"]) - len(record["lost"])
        if record["delta_passed"] != x["passed"] - y["passed"]:
            raise ValueError(f"{pair} inconsistent delta")
        for k in ("mean", "p95", "max", "drain"):
            record[k + "_delta"] = x[k + "_us"] - y[k + "_us"]
        for k in ("wait", "ttft", "response"):
            deltas = [q[k + "_delta"] for q in effects]
            record[k + "_worse"] = sum(v > 0 for v in deltas)
            record[k + "_max_delta"] = max(deltas)
            record[k + "_ids"] = [e["request_id"] for e in effects if e[k + "_delta"] == max(deltas)]
    return record, effects


def evaluate(items, data):
    result = {k: [] for k in HEAD}
    users, all_runs = {}, defaultdict(dict)
    for tag, case, model in items:
        key = tag["case_id"]
        rows = data[key]
        scores = {r["request_id"]: r["prefix_ok"] for r in rows["slo_requests"]}
        users[key] = {q["request_id"]: (q, scores[q["request_id"]]) for q in rows["requests"]}
        entry = summarize(tag, rows)
        result["runs"].append(entry)
        group = tuple(tag[k] for k in BASE.split())
        identity = tag["rule"] + str(tag["cap"] or "")
        if identity in all_runs[group]:
            raise ValueError(f"{key} repeated run")
        all_runs[group][identity] = entry
    for group, entries in all_runs.items():
        prefix = dict(zip(BASE.split(), group))
        size = prefix["m"]
        limits = ["fill" if c == size else "cap" + str(c) for c in range(1, size + 1)]
        values = [entries.get(k, {}) for k in limits]
        n = sum(v.get("status") == "complete" for v in values)
        valid = all(
            entries.get(k, {}).get("status") == "complete"
            for k in limits + ["first_only", "deadline", "split", "split_guard"]
        )
        for item in entries.values():
            item["complete"] = valid
        wins = []
        fast = []
        best = short = None
        if n == size:
            best = max(v["passed"] for v in values)
            short = min(v["drain_us"] for v in values)
            wins = [i for i, v in enumerate(values, 1) if v["passed"] == best]
            fast = [i for i, v in enumerate(values, 1) if v["drain_us"] == short]
        result["fixed"].append(
            dict(
                prefix,
                eligible_caps=n,
                best_pass=wins,
                best_drain=fast,
                most_passed=best,
                shortest_us=short,
            )
        )
        todo = [("split_guard", "split", entries.get("split", {}))]
        for ref in limits + ["first_only", "split", "split_guard"]:
            todo.append(("deadline", ref, entries.get(ref, {})))
        if prefix["policy"] != AR:
            for identity in entries:
                ar = all_runs[(*group[:5], AR, None)]
                todo.append((identity, "AR/" + identity, ar.get(identity, {})))
        for label, ref, b in todo:
            c = 1 + limits.index(ref) if ref in limits else None
            meta = dict(
                prefix, test=label, reference=ref, complete=valid, best_pass=c in wins, best_drain=c in fast
            )
            record, changes = contrast(meta, users, entries.get(label, {}), b)
            result["comparisons"].append(record)
            result["impacts"].extend(changes)
    return result
