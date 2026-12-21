"""Identity-preserving contrasts. No scheduling functions or future data."""

from collections import defaultdict
from itertools import product
from .batch_stats import check, encode
from .service_analysis import summarize, GROUP, COLUMNS, LAT

ORDER = ("ar_single", "root_only", "trim", "efficiency", "tree_rate", "tree_guard", "deadline_tree")
RULE = ("cap", "fill", "split", "split_guard", "first_only", "deadline")
METRICS = "steps selected accepted L P H D_calls X_calls V_calls Y_calls D_busy_us X_busy_us V_busy_us Y_busy_us wait_us_mean tpot_decode_us_mean".split()
TABLES = dict(
    runs=COLUMNS["runs"] + METRICS,
    fixed=COLUMNS["fixed"],
    pairs=(
        "case_id reference_id kind valid_n reason delta_passed rescued lost both_failed both_ok mean_delta "
        "p95_delta max_delta drain_delta wait_worse ttft_worse response_worse"
    ).split(),
    impacts=COLUMNS["impacts"],
    interaction=(
        "study flow objective model m B fill_eff fill_tree deadline_eff deadline_tree "
        "fill_root deadline_root valid_n I rescued lost fill_rescued fill_lost"
    ).split(),
)


def contrast(x, y, kind, people, out):
    pair = dict(case_id=x["case_id"], reference_id=y["case_id"])
    status = [x["status"], y["status"]]
    reason = "gap" if "gap" in status else "zero" if "zero" in status else "ok"
    record = dict.fromkeys(TABLES["pairs"])
    record.update(pair, kind=kind, reason=reason, valid_n=int(reason == "ok"))
    out["pairs"].append(record)
    if reason != "ok":
        return
    left = people[x["case_id"]]
    right = people[y["case_id"]]
    check(left.keys() == right.keys() and min(x["drain_us"], y["drain_us"]) > 0, "pair eligibility")
    outcomes = {k: [] for k in ("rescued", "lost", "both_failed", "both_ok")}
    worse = dict.fromkeys(LAT, 0)
    for rid, a in left.items():
        b = right[rid]
        check(
            all(a[k] == b[k] for k in ("arrival_us", "output", "stop_reason", "limit")), "pair outputs"
        )
        if not a["limit"]:
            continue
        hit, old = a["hit"], b["hit"]
        saved = hit and not old
        lost = old and not hit
        outcomes["rescued" if saved else "lost" if lost else "both_ok" if hit else "both_failed"].append(
            rid
        )
        delta = {}
        for k, col in LAT.items():
            value = a[col] - b[col]
            worse[k] += value > 0
            delta[k + "_delta"] = value
        out["impacts"].append(
            dict(
                pair,
                request_id=rid,
                passed=hit,
                reference_passed=old,
                saved=saved,
                lost=lost,
                **delta,
                less_wait_later_ttft=delta["wait_delta"] < 0 < delta["ttft_delta"],
            )
        )
    gain = x["passed"] - y["passed"]
    check(gain == len(outcomes["rescued"]) - len(outcomes["lost"]), "request conservation")
    record.update(
        delta_passed=gain,
        **{k: encode(v) for k, v in outcomes.items()},
        **{k + "_worse": v for k, v in worse.items()},
        **{k + "_delta": x[k + "_us"] - y[k + "_us"] for k in ("mean", "max", "p95", "drain")},
    )


def edge(x, y):
    a, b = x["policy"], y["policy"]
    same = (x["rule"], x["cap"]) == (y["rule"], y["cap"])
    if a != b and b == "ar_single":
        if same:
            return "same_ar"
        if y["rule"] == "fill":
            return "fill_ar"
        if y["cap"]:
            return "fixed_ar"
    if x["B"] != y["B"]:
        return
    if a == b and RULE.index(x["rule"]) > RULE.index(y["rule"]):
        return "admission"
    if same and ORDER.index(a) > ORDER.index(b):
        if (a, b) in (("deadline_tree", "tree_guard"), ("tree_guard", "tree_rate")):
            return "ablation"
        return "tree"


def analyze(items, data):
    out = {k: [] for k in TABLES}
    people = {}
    grids = defaultdict(list)
    groups = defaultdict(dict)
    for tag, _ in items:
        key = tag["case_id"]
        rows = data[key]
        run = summarize(tag, rows)
        run.update({k: rows["summary"][0][k] for k in METRICS})
        run["complete"] = run["status"] == "complete"
        out["runs"].append(run)
        statuses = {r["request_id"]: r["prefix_ok"] for r in rows["slo_requests"]}
        people[key] = {r["request_id"]: dict(r, hit=statuses[r["request_id"]]) for r in rows["requests"]}
        group = tuple(tag[k] for k in GROUP)
        ident = tag["rule"] + str(tag["cap"] or "")
        check(ident not in groups[group], "repeated trial")
        groups[group][ident] = run
        grids[group[:5]].append(run)
    for key, runs in grids.items():
        for x, y in product(runs, repeat=2):
            kind = edge(x, y)
            if kind:
                contrast(x, y, kind, people, out)
    links = {(p["case_id"], p["reference_id"]): p for p in out["pairs"]}
    for key, choices in groups.items():
        hdr = dict(zip(GROUP, key))
        m = hdr["m"]
        caps = {
            x["cap"] or m: x for x in choices.values() if x["rule"] in ("fill", "cap") and x["complete"]
        }
        ok = len(caps) == m
        a = max(r["passed"] for r in caps.values()) if ok else None
        d = min(r["drain_us"] for r in caps.values()) if ok else None
        out["fixed"].append(
            dict(
                hdr,
                eligible_caps=len(caps),
                most_passed=a,
                shortest_us=d,
                best_pass=encode(sorted(i for i, r in caps.items() if r["passed"] == a)),
                best_drain=encode(sorted(i for i, r in caps.items() if r["drain_us"] == d)),
            )
        )
        if hdr.pop("policy") != "deadline_tree":
            continue

        def get(policy, rule):
            return groups.get((*key[:5], policy, key[-1]), {}).get(rule)

        row = dict.fromkeys(TABLES["interaction"])
        row.update(hdr)
        for label, policy in [("eff", "efficiency"), ("tree", "deadline_tree"), ("root", "root_only")]:
            for rule in ("fill", "deadline"):
                r = get(policy, rule)
                if r:
                    row[rule + "_" + label] = r["passed"]
        # A numeric zero is also emitted for a trial without eligible requests.
        # Require the actual two output-checked contrasts, including their denominators.
        effects = {}
        for rule in ("fill", "deadline"):
            tree, ref = get("deadline_tree", rule), get("efficiency", rule)
            if all(r and r["complete"] and r["eligible"] > 0 and r["drain_us"] > 0
                   for r in (tree, ref)):
                pair = links[tree["case_id"], ref["case_id"]]
                if pair["valid_n"]:
                    effects[rule] = pair
        row["valid_n"] = int(len(effects) == 2)
        if row["valid_n"]:
            row["I"] = row["deadline_tree"] - row["deadline_eff"] - row["fill_tree"] + row["fill_eff"]
            for rule, prefix in [("fill", "fill_"), ("deadline", "")]:
                pair = effects[rule]
                for k in ("rescued", "lost"):
                    row[prefix + k] = pair[k]
        out["interaction"].append(row)
    return out
