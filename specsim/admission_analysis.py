"""Post-run analysis keyed by the external factorial plan. Never consulted by admission."""

from collections import defaultdict
from .batch_stats import check, encode

AR = "ar_single"
DYNAMIC = ("split", "split_guard")
BASE = "flow model m policy B".split()
METRICS = (
    "drain_us e2e_us_mean e2e_us_p95 e2e_us_max ttft_decode_us_mean ttft_decode_us_max "
    "wait_us_max queue_area_us deferred_count deferred_us"
).split()
LAT = ("wait_us", "ttft_decode_us", "e2e_us")
PAIR = BASE + "test reference case_id reference_id".split()
COLUMNS = dict(
    members=BASE + "rule cap case_id status group_complete requests calls quotes".split() + METRICS,
    best=BASE + "metric eligible_caps caps value split_delta split_guard_delta".split(),
    totals="model m policy B costs flows c valid_n total_us best_caps".split(),
    pairs=PAIR
    + "status reference_status group_complete reason offered_n valid_n speedup".split()
    + [k + "_delta" for k in METRICS]
    + [k + "_" + s for k in LAT for s in ("better", "equal", "worse", "worst", "ids")],
    effects=PAIR + ["request_id"] + [k + "_delta" for k in LAT],
)


def comparisons(m, policy):
    for dynamic in DYNAMIC:
        for c in range(1, m + 1):
            yield dynamic, policy, c
    if policy != AR:
        yield m, AR, m
        yield "split", AR, m
        yield "split", AR, "split"
        yield "split_guard", AR, "split_guard"


def label(action, m, ar):
    name = ("fill" if action == m else f"cap{action}") if type(action) is int else action
    return ("AR/" if ar else "") + name


def analyze(matches, data):
    result = {k: [] for k in COLUMNS}
    grouped = defaultdict(dict)
    people = defaultdict(dict)
    decisions = defaultdict(list)
    waits = defaultdict(list)
    for row in data["requests"]:
        people[row["case_id"]][row["request_id"]] = row
    for row in data["decisions"]:
        decisions[row["case_id"]].append(row)
    for row in data["admission_requests"]:
        waits[row["case_id"]].append(row)
    summary = {s["case_id"]: s for s in data["summary"]}
    pools = defaultdict(list)
    for tags, plan in matches:
        key = tags["case_id"]
        s = summary[key]
        pos = [r for r in people[key].values() if r["limit"]]
        row = dict(
            tags,
            status=s["status"],
            requests=len(pos),
            calls=len(decisions[key]),
            quotes=sum(t["quotes"] for t in decisions[key]),
            **{k: s[k] for k in METRICS if k in s},
        )
        for k in LAT:
            row[k + "_max"] = max((r[k] for r in pos if r[k] is not None), default=None)
        for k in ("deferred_us", "deferred_count"):
            row[k] = sum(w[k] for w in waits[key])
        result["members"].append(row)
        index = tuple(tags[k] for k in BASE)
        slot = tags["cap"] or (tags["m"] if tags["rule"] == "fill" else tags["rule"])
        check(slot not in grouped[index], "duplicate admission rule")
        grouped[index][slot] = row
        if len(grouped[index]) == 1:
            prices = {"v": plan["v"]}
            if tags["policy"] != AR:
                prices.update({k: plan[k] for k in "dxy"})
            pools[(*index[1:], encode(prices))].append(grouped[index])

    for index, runs in grouped.items():
        flow, model, m, policy, budget = index
        meta = dict(zip(BASE, index))
        fixed = range(1, m + 1)
        eligible = [c for c in fixed if c in runs and runs[c]["status"] == "complete"]
        complete = len(eligible) == m and all(
            d in runs and runs[d]["status"] == "complete" for d in DYNAMIC
        )
        for row in runs.values():
            row["group_complete"] = complete
        for metric in METRICS:
            value = min(runs[c][metric] for c in fixed) if len(eligible) == m else None
            caps = [c for c in eligible if runs[c][metric] == value]
            best = dict(meta, metric=metric, eligible_caps=len(eligible), caps=encode(caps), value=value)
            for d in DYNAMIC:
                ok = value is not None and d in runs and runs[d]["status"] == "complete"
                best[d + "_delta"] = runs[d][metric] - value if ok else None
            result["best"].append(best)
        for test, other, base in comparisons(m, policy):
            cross = other != policy
            ref = grouped[flow, model, m, AR, None] if cross else runs
            x, y = runs.get(test, {}), ref.get(base, {})
            pair = dict(
                meta,
                test=label(test, m, False),
                reference=label(base, m, cross),
                case_id=x.get("case_id"),
                reference_id=y.get("case_id"),
            )
            left, right = x.get("status", "missing"), y.get("status", "missing")
            reason = next((s for s in ("missing", "gap", "zero") if s in (left, right)), "ok")
            record = dict(
                pair,
                status=left,
                reference_status=right,
                group_complete=complete,
                reason=reason,
                offered_n=int(bool(x and y)),
                valid_n=int(reason == "ok"),
            )
            result["pairs"].append(record)
            if reason != "ok":
                continue
            a, b = people[x["case_id"]], people[y["case_id"]]
            check(
                a.keys() == b.keys()
                and all(
                    (r["arrival_us"], r["output"]) == (b[k]["arrival_us"], b[k]["output"])
                    for k, r in a.items()
                ),
                f"{pair} unequal output",
            )
            record["speedup"] = y["drain_us"] / x["drain_us"]
            for k in METRICS:
                record[k + "_delta"] = x[k] - y[k]
            deltas = {k: {} for k in LAT}
            for rid, r in a.items():
                if not r["limit"]:
                    continue
                effect = dict(pair, request_id=rid)
                for k in LAT:
                    deltas[k][rid] = effect[k + "_delta"] = r[k] - b[rid][k]
                result["effects"].append(effect)
            for k, values in deltas.items():
                worst = max(values.values())
                record.update(
                    {
                        k + "_better": sum(v < 0 for v in values.values()),
                        k + "_equal": sum(v == 0 for v in values.values()),
                        k + "_worse": sum(v > 0 for v in values.values()),
                        k + "_worst": worst,
                        k + "_ids": encode([rid for rid, v in values.items() if v == worst]),
                    }
                )

    for (model, m, policy, budget, prices), runs in pools.items():
        costs = {}
        for c in range(1, m + 1):
            costs[c] = [r[c]["drain_us"] for r in runs if c in r and r[c]["status"] == "complete"]
        good = all(len(v) == len(runs) for v in costs.values())
        minimum = min(map(sum, costs.values())) if good else None
        best = [c for c, v in costs.items() if sum(v) == minimum]
        for c, v in costs.items():
            result["totals"].append(
                dict(
                    model=model,
                    m=m,
                    policy=policy,
                    B=budget,
                    costs=prices,
                    flows=len(runs),
                    c=c,
                    valid_n=len(v),
                    total_us=sum(v) if len(v) == len(runs) else None,
                    best_caps=encode(best),
                )
            )
    return result
