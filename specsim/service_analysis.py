"""Post-execution contrasts. A trial belongs to one immutable flow/rate/objective."""

from collections import Counter, defaultdict
from .batch_stats import check, encode

AR = "ar_single"
GROUP = "study flow objective model m policy B".split()
OUTCOMES = "on_time late false_on_time false_late censored".split()
LAT = {"wait": "wait_us", "ttft": "ttft_decode_us", "response": "e2e_us"}
BASE = "case_id reference_id".split()
COLUMNS = dict(
    runs=GROUP
    + "rule cap case_id status complete passed eligible drain_us mean_us p95_us max_us mean_ttft_us "
    "max_ttft_us max_wait_us calls offers smaller changed first_change_us".split()
    + OUTCOMES,
    fixed=GROUP + "eligible_caps best_pass most_passed best_drain shortest_us".split(),
    comparisons=GROUP
    + "test reference".split()
    + BASE
    + "status reference_status reason valid_n complete delta_passed rescued lost both_failed both_ok "
    "mean_delta p95_delta max_delta drain_delta best_pass best_drain".split()
    + [k + "_" + v for k in LAT for v in ("worse", "max_delta", "ids")],
    impacts=BASE
    + "request_id passed reference_passed saved lost wait_delta ttft_delta response_delta "
    "less_wait_later_ttft".split(),
)


def summarize(tag, tables):
    (s,) = tables["summary"]
    (slo,) = tables["slo"]
    req = [r for r in tables["requests"] if r["limit"]]
    quotes = defaultdict(list)
    for q in tables["admission_quotes"]:
        quotes[q["decision_id"]].append((q["J"], -q["a"]))
    ds = tables["decisions"]
    changed = [
        d["t_us"] for d in ds if quotes[d["decision_id"]] and d["a"] != -min(quotes[d["decision_id"]])[1]
    ]
    counts = Counter(r["outcome"] for r in tables["forecasts"] if r["chosen"])

    def high(field):
        return max((r[field] for r in req if r[field] is not None), default=None)

    return dict(
        tag,
        status=s["status"],
        passed=slo["passed"],
        eligible=slo["eligible"],
        drain_us=s["drain_us"],
        mean_us=s["e2e_us_mean"],
        p95_us=s["e2e_us_p95"],
        max_us=high("e2e_us"),
        mean_ttft_us=s["ttft_decode_us_mean"],
        max_ttft_us=high("ttft_decode_us"),
        max_wait_us=high("wait_us"),
        calls=len(ds),
        offers=len(tables["admission_quotes"]),
        smaller=sum(d["a"] < d["u"] for d in ds),
        changed=len(changed) if quotes and tables["admission_quotes"] else None,
        first_change_us=next(iter(changed), None),
        **{k: counts[k] for k in OUTCOMES},
    )


def analyze(items, data):
    tables = {k: [] for k in COLUMNS}
    grid, users = defaultdict(dict), {}
    for tag, _ in items:
        key = tag["case_id"]
        trial = data[key]
        row = summarize(tag, trial)
        tables["runs"].append(row)
        group = tuple(tag[k] for k in GROUP)
        label = tag["rule"] if tag["cap"] is None else f"cap{tag['cap']}"
        check(label not in grid[group], f"duplicate identity {key}")
        grid[group][label] = row
        passed = {r["request_id"]: r["prefix_ok"] for r in trial["slo_requests"]}
        users[key] = {r["request_id"]: dict(r, passed=passed[r["request_id"]]) for r in trial["requests"]}

    for group, variants in grid.items():
        meta = dict(zip(GROUP, group))
        m = meta["m"]
        caps = {f"cap{c}": c for c in range(1, m)} | {"fill": m}
        fixed = {
            c: variants[k] for k, c in caps.items() if k in variants and variants[k]["status"] == "complete"
        }
        good = len(fixed) == m
        complete = good and all(
            variants.get(r, {}).get("status") == "complete"
            for r in ("deadline", "first_only", "split", "split_guard")
        )
        for row in variants.values():
            row["complete"] = complete
        n = max(r["passed"] for r in fixed.values()) if good else None
        t = min(r["drain_us"] for r in fixed.values()) if good else None
        winners = [c for c, r in fixed.items() if r["passed"] == n]
        fastest = [c for c, r in fixed.items() if r["drain_us"] == t]
        tables["fixed"].append(
            dict(
                meta,
                eligible_caps=len(fixed),
                best_pass=encode(winners),
                most_passed=n,
                best_drain=encode(fastest),
                shortest_us=t,
            )
        )
        contrasts = [("deadline", ref, False) for ref in (*caps, "split", "split_guard", "first_only")]
        contrasts.append(("split_guard", "split", False))
        if meta["policy"] != AR:
            contrasts.extend((rule, rule, True) for rule in variants)
        for test, ref, cross in contrasts:
            x = variants.get(test, {})
            y = (grid[group[:-2] + (AR, None)] if cross else variants).get(ref, {})
            a, b = x.get("status", "missing"), y.get("status", "missing")
            reason = next((w for w in ("missing", "gap", "zero") if w in (a, b)), "ok")
            pair = dict(case_id=x.get("case_id"), reference_id=y.get("case_id"))
            record = dict(
                meta,
                **pair,
                test=test,
                reference=("AR/" if cross else "") + ref,
                status=a,
                reference_status=b,
                reason=reason,
                valid_n=int(reason == "ok"),
                complete=complete,
                best_pass=not cross and caps.get(ref) in winners,
                best_drain=not cross and caps.get(ref) in fastest,
            )
            tables["comparisons"].append(record)
            if reason != "ok":
                continue
            left, right = users[x["case_id"]], users[y["case_id"]]
            check(
                min(x["drain_us"], y["drain_us"]) > 0
                and left.keys() == right.keys()
                and all(
                    (r["output"], r["arrival_us"], r["stop_reason"])
                    == (right[k]["output"], right[k]["arrival_us"], right[k]["stop_reason"])
                    for k, r in left.items()
                ),
                f"{pair} inconsistent complete output",
            )
            saved, lost, bad, ok = [], [], [], []
            changes = {k: {} for k in LAT}
            for rid, r in left.items():
                if not r["limit"]:
                    continue
                u, v = r["passed"], right[rid]["passed"]
                (ok if u and v else saved if u else lost if v else bad).append(rid)
                effect = dict(
                    pair, request_id=rid, passed=u, reference_passed=v, saved=u and not v, lost=v and not u
                )
                for name, col in LAT.items():
                    changes[name][rid] = effect[name + "_delta"] = r[col] - right[rid][col]
                effect["less_wait_later_ttft"] = effect["wait_delta"] < 0 < effect["ttft_delta"]
                tables["impacts"].append(effect)
            delta = x["passed"] - y["passed"]
            check(delta == len(saved) - len(lost), "success count mismatch")
            record.update(
                delta_passed=delta,
                rescued=encode(saved),
                lost=encode(lost),
                both_failed=encode(bad),
                both_ok=encode(ok),
            )
            for k in ("mean", "p95", "max", "drain"):
                record[k + "_delta"] = x[k + "_us"] - y[k + "_us"]
            for k, diffs in changes.items():
                high = max(diffs.values())
                record[k + "_worse"] = sum(d > 0 for d in diffs.values())
                record[k + "_max_delta"] = high
                record[k + "_ids"] = encode([r for r in diffs if diffs[r] == high])
    return tables
