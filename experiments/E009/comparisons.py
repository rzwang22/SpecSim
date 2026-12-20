"""Independent input-side pairing, response tails and optimal fixed sets."""

from collections import defaultdict
from itertools import product

from experiments.E006.ledger import encoded

GROUP = "flow model m policy B"
METRICS = (
    "drain_us e2e_us_mean e2e_us_p95 e2e_us_max ttft_decode_us_mean ttft_decode_us_max "
    "wait_us_max queue_area_us deferred_count deferred_us"
)
PAIR = GROUP + " test reference case_id reference_id"
LAT = ("wait_us", "ttft_decode_us", "e2e_us")
HEADERS = dict(
    members=GROUP + " rule cap case_id status group_complete requests calls quotes " + METRICS,
    best=GROUP + " metric eligible_caps caps value split_delta split_guard_delta",
    totals="model m policy B costs flows c valid_n total_us best_caps",
    pairs=PAIR
    + " status reference_status group_complete reason offered_n valid_n speedup"
    + "".join(" " + k + "_delta" for k in METRICS.split())
    + "".join(f" {k}_{suffix}" for k in LAT for suffix in ("better", "equal", "worse", "worst", "ids")),
    effects=PAIR + " request_id wait_us_delta ttft_decode_us_delta e2e_us_delta",
)
KEYS = dict(
    members="case_id",
    best=GROUP + " metric",
    totals="model m policy B costs c",
    pairs=GROUP + " test reference",
    effects="case_id reference_id request_id",
)


def pair(result, who, against, left, right, group, complete, users):
    key = dict(
        group, test=who, reference=against, case_id=left.get("case_id"), reference_id=right.get("case_id")
    )
    status = [x.get("status", "missing") for x in (left, right)]
    why = (
        "missing"
        if "missing" in status
        else "gap"
        if "gap" in status
        else "zero"
        if "zero" in status
        else "ok"
    )
    row = dict(
        key,
        status=status[0],
        reference_status=status[1],
        group_complete=complete,
        reason=why,
        offered_n=int("missing" not in status),
        valid_n=int(why == "ok"),
        speedup=None,
    )
    result["pairs"].append(row)
    for metric in METRICS.split():
        row[metric + "_delta"] = left[metric] - right[metric] if why == "ok" else None
    if why == "ok":
        row["speedup"] = right["drain_us"] / left["drain_us"]
        a, b = users[left["case_id"]], users[right["case_id"]]
        if list(a) != list(b) or any(a[r]["output"] != b[r]["output"] for r in a):
            raise ValueError(f"mismatch in complete output {key}")
        for rid in a:
            effect = dict(key, request_id=rid)
            for metric in LAT:
                effect[metric + "_delta"] = a[rid][metric] - b[rid][metric]
            result["effects"].append(effect)
    for metric in LAT:
        values = [a[r][metric] - b[r][metric] for r in a] if why == "ok" else []
        high = max(values, default=None)
        for suffix, v in zip(
            ("better", "equal", "worse", "worst", "ids"),
            (
                len([x for x in values if x < 0]),
                values.count(0),
                len([x for x in values if x > 0]),
                high,
                [r for r, x in zip(a, values) if x == high] if values else [],
            ),
        ):
            row[metric + "_" + suffix] = v if values else None


def evaluate(items, data):
    result = {name: [] for name in HEADERS}
    users = {}
    grid = defaultdict(dict)
    aggregate = defaultdict(dict)
    for tag, case, model in items:
        key = tag["case_id"]
        rows = data[key]
        users[key] = {r["request_id"]: r for r in rows["requests"] if r["limit"]}
        (summary,) = rows["summary"]
        member = dict(
            tag,
            status=summary["status"],
            requests=len(users[key]),
            calls=len(rows["steps"]),
            quotes=len(rows["admission_quotes"]),
        )
        for field in METRICS.split():
            if field.endswith("_max"):
                member[field] = max(
                    (r[field[:-4]] for r in users[key].values() if r[field[:-4]] is not None), default=None
                )
            elif field.startswith("deferred"):
                member[field] = sum(r[field] for r in rows["admission_requests"])
            else:
                member[field] = summary[field]
        result["members"].append(member)
        cell = grid[tag["flow"], tag["model"], tag["policy"], tag["B"]]
        name = "cap" + str(tag["cap"]) if tag["rule"] == "cap" else tag["rule"]
        if name in cell:
            raise ValueError(f"duplicate combination {key}")
        cell[name] = member
        prices = dict(v={k: v for k, v in model.items() if k != "id"})
        if tag["B"] is not None:
            prices.update(d=case["d"], x=case["x"], y=case["y"])
        aggregate[tag["model"], case["m"], tag["policy"], tag["B"], encoded(prices)][case["id"]] = cell
    for (flow, model, policy, budget), cell in grid.items():
        group = {k: next(iter(cell.values()))[k] for k in GROUP.split()}
        m = group["m"]
        fixed = [f"cap{i}" for i in range(1, m)] + ["fill"]
        dynamic = ["split", "split_guard"]
        complete = all(cell.get(rule, {}).get("status") == "complete" for rule in fixed + dynamic)
        for member in cell.values():
            member["group_complete"] = complete
        eligible = [r for r in fixed if cell.get(r, {}).get("status") == "complete"]
        for metric in METRICS.split():
            values = [cell[r][metric] for r in eligible]
            opt = min(values) if len(eligible) == m else None
            record = dict(
                group,
                metric=metric,
                eligible_caps=len(values),
                value=opt,
                caps=[i for i, x in enumerate(values, 1) if opt is not None and x == opt],
            )
            for rule in dynamic:
                valid = opt is not None and cell.get(rule, {}).get("status") == "complete"
                record[rule + "_delta"] = cell[rule][metric] - opt if valid else None
            result["best"].append(record)
        for test, ref in product(dynamic, fixed):
            pair(result, test, ref, cell.get(test, {}), cell.get(ref, {}), group, complete, users)
        if policy != "ar_single":
            ar = grid[flow, model, "ar_single", None]
            for test, ref in [
                ("fill", "fill"),
                ("split", "fill"),
                ("split", "split"),
                ("split_guard", "split_guard"),
            ]:
                pair(result, test, "AR/" + ref, cell.get(test, {}), ar.get(ref, {}), group, complete, users)
    for (model, m, p, b, prices), cells in aggregate.items():
        totals = []
        for c in range(1, m + 1):
            column = [cell.get(f"cap{c}" if c < m else "fill", {}) for cell in cells.values()]
            valid = [r["drain_us"] for r in column if r.get("status") == "complete"]
            totals.append(
                dict(
                    model=model,
                    m=m,
                    policy=p,
                    B=b,
                    costs=prices,
                    flows=len(cells),
                    c=c,
                    valid_n=len(valid),
                    total_us=sum(valid) if len(valid) == len(cells) else None,
                )
            )
        values = [r["total_us"] for r in totals]
        winners = [] if None in values else [i for i, t in enumerate(values, 1) if t == min(values)]
        for row in totals:
            result["totals"].append(dict(row, best_caps=winners))
    return result
