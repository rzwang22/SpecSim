"""Independent comparison matrix built from input-derived results."""

from collections import defaultdict
from experiments.E010.comparisons import HEAD as OLD, summarize, contrast

METRICS = "steps selected accepted L P H D_calls X_calls V_calls Y_calls D_busy_us X_busy_us V_busy_us Y_busy_us wait_us_mean tpot_decode_us_mean"
HEAD = dict(
    runs=OLD["runs"] + " " + METRICS,
    fixed=OLD["fixed"],
    pairs="case_id reference_id kind valid_n reason delta_passed rescued lost both_failed both_ok mean_delta "
    "p95_delta max_delta drain_delta wait_worse ttft_worse response_worse",
    impacts=OLD["impacts"],
    interaction="study flow objective model m B fill_eff fill_tree deadline_eff deadline_tree "
    "fill_root deadline_root valid_n I rescued lost fill_rescued fill_lost",
)
GROUP = "study flow objective model m"
KEY = dict(
    runs="case_id",
    fixed=GROUP + " policy B",
    pairs="case_id reference_id",
    impacts="case_id reference_id request_id",
    interaction=GROUP + " B",
)


def evaluate(items, data):
    out = {k: [] for k in HEAD}
    flows = defaultdict(dict)
    people = {}
    for tag, c, rate in items:
        key = tag["case_id"]
        trial = data[key]
        passed = {p["request_id"]: p["prefix_ok"] for p in trial["slo_requests"]}
        people[key] = {p["request_id"]: (p, passed[p["request_id"]]) for p in trial["requests"]}
        x = summarize(tag, trial)
        x.update(
            complete=x["status"] == "complete", **{k: trial["summary"][0][k] for k in METRICS.split()}
        )
        out["runs"].append(x)
        flow = flows[tuple(x[k] for k in GROUP.split())]
        identity = x["policy"], x["B"], x["rule"], x["cap"]
        if identity in flow:
            raise ValueError(f"duplicate {key}")
        flow[identity] = x

    for group, part in flows.items():
        hdr = dict(zip(GROUP.split(), group))
        size = hdr["m"]
        labels = ["deadline_tree", "tree_guard", "tree_rate", "efficiency", "trim", "root_only"]
        controls = ["deadline", "first_only", "split_guard", "split", "fill", "cap"]
        for (sel, b, action, cap), x in part.items():
            refs = {}
            if sel != "ar_single":
                for key in part:
                    who, _, act, n = key
                    if who == "ar_single":
                        if (act, n) == (action, cap):
                            refs[key] = "same_ar"
                        elif act == "fill":
                            refs[key] = "fill_ar"
                        elif n:
                            refs[key] = "fixed_ar"
                for who in labels[labels.index(sel) + 1 :]:
                    ablation = (sel, who) in [
                        ("deadline_tree", "tree_guard"),
                        ("tree_guard", "tree_rate"),
                    ]
                    refs[who, b, action, cap] = "ablation" if ablation else "tree"
            for ref in controls[controls.index(action) + 1 :]:
                for i in range(1, size) if ref == "cap" else [None]:
                    refs[sel, b, ref, i] = "admission"
            for key, kind in refs.items():
                if key not in part:
                    continue
                y = part[key]
                row, impact = contrast({}, people, x, y)
                if row["valid_n"] and (x["drain_us"] <= 0 or y["drain_us"] <= 0):
                    raise ValueError("duration")
                row.update(kind=kind)
                out["pairs"].append({field: row[field] for field in HEAD["pairs"].split()})
                out["impacts"].extend(impact)

        for sel, b in dict.fromkeys(k[:2] for k in part):
            caps = [part.get((sel, b, "cap", i)) for i in range(1, size)] + [
                part.get((sel, b, "fill", None))
            ]
            valid = {i: x for i, x in enumerate(caps, 1) if x and x["complete"]}
            best = fast = None
            if len(valid) == size:
                best = max(r["passed"] for r in valid.values())
                fast = min(r["drain_us"] for r in valid.values())
            out["fixed"].append(
                dict(
                    hdr,
                    policy=sel,
                    B=b,
                    eligible_caps=len(valid),
                    most_passed=best,
                    shortest_us=fast,
                    best_pass=[i for i, r in valid.items() if r["passed"] == best],
                    best_drain=[i for i, r in valid.items() if r["drain_us"] == fast],
                )
            )
            if sel != "deadline_tree":
                continue
            cross = dict.fromkeys(HEAD["interaction"].split())
            cross.update(hdr, B=b, valid_n=0)
            effects = []
            for r in ("fill", "deadline"):
                tree = part.get((sel, b, r, None), {})
                base = part.get(("efficiency", b, r, None), {})
                cross[r + "_tree"] = tree.get("passed")
                cross[r + "_eff"] = base.get("passed")
                cross[r + "_root"] = part.get(("root_only", b, r, None), {}).get("passed")
                if tree.get("complete") and base.get("complete"):
                    delta, _ = contrast({}, people, tree, base)
                    effects.append(delta)
            if len(effects) == 2:
                f, d = effects
                cross.update(
                    valid_n=1,
                    I=d["delta_passed"] - f["delta_passed"],
                    rescued=d["rescued"],
                    lost=d["lost"],
                    fill_rescued=f["rescued"],
                    fill_lost=f["lost"],
                )
            out["interaction"].append(cross)
    return out
