"""Rebuild pair and budget populations from audited request lifetimes and intervals."""

from experiments.E006.ledger import encoded

FIELDS = ("e2e_us_mean", "e2e_us_p95", "late_wait_us", "late_ttft_us")


def attributes(data, key, histories):
    (s,) = data["summary"]
    req = data["requests"]
    earliest = min((r["arrival_us"] for r in req if r["limit"]), default=0)
    later = [r for r in req if r["limit"] and r["arrival_us"] > earliest]

    def mean(column):
        if later and not any(row[column] is None for row in later):
            return sum(row[column] for row in later) / len(later)

    identity = [(r["request_id"], r["arrival_us"], r["limit"], r["output"]) for r in req]
    history = encoded(
        [
            identity,
            [[r["stop_us"], r["stop_reason"]] for r in req],
            [
                [w[k] for k in ("start_us", "stage", "members", "duration_us", "L", "P")]
                for w in data["works"]
            ],
        ]
    )
    first = histories.setdefault(history, key)
    span = s["active_span_us"]
    return identity, dict(
        case_id=key,
        covered=s["covered"],
        drain_us=s["drain_us"],
        active_span_us=span,
        status="gap" if span is None else "zero" if span == 0 else "complete",
        service_duplicate_of=None if first == key else first,
        late_n=len(later),
        late_wait_us=mean("wait_us"),
        late_ttft_us=mean("ttft_decode_us"),
        e2e_us_mean=s["e2e_us_mean"],
        e2e_us_p95=s["e2e_us_p95"],
    )


def evaluate(cases, data):
    histories = {}
    attrs = {key: attributes(rows, key, histories) for key, rows in data.items()}
    result = dict(members=[], pairs=[], counts=[], best=[])
    for case in cases:
        for model in case["models"]:
            prefix = case["id"] + "-" + model["id"] + "-"
            policies = case["policies"]
            options = {}
            if "trim" in policies:
                for b in case["budgets"]:
                    _, control = attrs[prefix + "trim-B" + str(b)]
                    if control["active_span_us"]:
                        options[b] = control["active_span_us"]
            fastest = min(options.values(), default=None)
            winners = [b for b in options if options[b] == fastest]
            for b in case["budgets"]:
                names = ["ar_single", *policies]
                ids = {p: prefix + p + (f"-B{b}" if p in policies else "") for p in names}
                observations = {p: attrs[t][1] for p, t in ids.items()}
                outcomes = {p: attrs[t][0] for p, t in ids.items()}
                times = [r["active_span_us"] for r in observations.values()]
                all_valid = all(times) and all(v == outcomes["ar_single"] for v in outcomes.values())
                context = dict(group=case["id"], model=model["id"], B=b)
                for p, member in observations.items():
                    rank = sorted(times).index(member["active_span_us"]) + 1 if all_valid else None
                    reuse = p == "ar_single" and b != case["budgets"][0]
                    result["members"].append(dict(**member, **context, policy=p, ar_reused=reuse, rank=rank))
                if "trim" in policies and "efficiency" in policies:
                    t = observations["efficiency"]["active_span_us"]
                    valid = (
                        t
                        and fastest
                        and all(attrs[prefix + f"trim-B{w}"][0] == outcomes["efficiency"] for w in winners)
                    )
                    result["best"].append(
                        dict(
                            **context,
                            policy="efficiency",
                            case_id=ids["efficiency"],
                            best_trim_us=fastest,
                            best_budgets=encoded(winners),
                            vs_best_us=t - fastest if valid else None,
                        )
                    )
                for ref in ("ar_single", "trim", "global"):
                    if ref not in names:
                        continue
                    for p in policies:
                        if ref != "ar_single" and (p, ref) not in (
                            ("trim", "global"),
                            ("efficiency", "trim"),
                        ):
                            continue
                        a, c = observations[p], observations[ref]
                        left, right = a["active_span_us"], c["active_span_us"]
                        problem = []
                        if not left:
                            problem.append("policy_" + a["status"])
                        if not right:
                            problem.append("reference_" + c["status"])
                        if left and right and outcomes[p] != outcomes[ref]:
                            problem.append("different_flow_or_output")
                        key = dict(**context, policy=p, reference=ref, case_id=ids[p], reference_id=ids[ref])
                        pair = dict(
                            **key,
                            reason="|".join(problem),
                            speedup=right / left if not problem else None,
                            span_delta_us=left - right if not problem else None,
                            drain_delta_us=a["drain_us"] - c["drain_us"] if not problem else None,
                        )
                        n = dict(
                            **key,
                            offered_n=1,
                            valid_n=int(not problem),
                            common_n=int(all_valid),
                            all_six_n=int(all_valid and len(names) == 6),
                        )
                        for metric in FIELDS:
                            valid = not problem and None not in (a[metric], c[metric])
                            pair[metric + "_delta"] = a[metric] - c[metric] if valid else None
                            n[metric + "_n"] = int(valid)
                            n[metric + "_common_n"] = int(
                                all_valid and None not in [r[metric] for r in observations.values()]
                            )
                        result["pairs"].append(pair)
                        result["counts"].append(n)
    return result
