"""Expected analysis records from the input oracle, without reading any analysis tables."""
from collections import defaultdict

# This is the audit contract. Do not derive it from the exporter's fields.
COLUMNS = {
    "quotes.csv": ("case_id step select_us n B clipped k L P H idle numerator V_us fallback "
                   "penalty_us step_us chosen work_id"),
    "contrasts.csv": ("case_id group model B control_id ar_reused ar_duplicate_of status "
                      "round_robin_us global_us progress_us trim_us efficiency_us ar_us "
                      "trim_vs_global_us vs_trim_us vs_ar_us clipped declined latest_stop_us "
                      "mean_completion_us drain_us accepted output_tokens L P H idle D_busy_us "
                      "V_busy_us V_fallbacks V_penalty_us X_busy_us Y_busy_us"),
    "members.csv": ("group model B policy case_id covered drain_us D_busy_us V_busy_us X_busy_us "
                    "Y_busy_us status rank"),
    "pairs.csv": "group model B policy case_id reference reference_id status reason delta_us speedup",
    "counts.csv": "scope policy reference total valid gap zero faster tied slower",
}
KEYS = {
    "quotes.csv": "case_id step k",
    "contrasts.csv": "group model B",
    "members.csv": "group model B policy",
    "pairs.csv": "group model B policy reference",
    "counts.csv": "scope policy reference",
}
ORDER = ("round_robin", "global", "progress", "trim", "efficiency", "ar_single")
SEVERITY = ("complete", "zero", "gap")


def quotes(key, ref, budget):
    """Join the oracle's full menu to the unique V interval and audited physical ID."""
    v = {w[0]: (wid, w[3]-w[2], len(w[4]))
         for w, wid in zip(ref["works"], ref["work_ids"], strict=True) if w[1] == "V"}
    records = ref["records"]
    for decision, menu in zip(records.get("select", []), records.get("analysis", []), strict=True):
        step, time, picks, idle = decision
        job, duration, n = v[step]
        for q in menu["quotes"]:
            k = q["k"]
            chosen = k == len(picks)
            if chosen and (q["V_us"] != duration or budget-n-k != idle):
                raise ValueError(f"quotes.csv key {(key, step, k)!r} inconsistent V_us or idle")
            yield (key, step, time, n, budget, len(menu["clipped"]), k, n+k, q["P"], q["P"]-n-k,
                   budget-n-k, q.get("numerator"), q["V_us"], q["fallback"], q["penalty_us"],
                   q["step_us"], chosen, job if chosen else None)


def busy(ref, stage):
    return sum(b-a for _, kind, a, b, _ in ref["works"] if kind == stage)


def metrics(ref):
    """Derive Efficiency-only fields from request, decision and interval histories."""
    if ref is None:
        return (None,)*17
    menus = ref["records"].get("analysis", [])
    choices = ref["records"].get("select", [])
    trimmed = sum(len(m["clipped"]) for m in menus)
    declined = sum(len(m["order"]) for m in menus)-trimmed-sum(len(d[2]) for d in choices)
    requests = list(ref["requests"].values())
    shapes = ref["shapes"]
    return (trimmed, declined, max((r["stop_us"] for r in requests), default=None),
            ref["mean_completion_us"], ref["drain_us"], sum(r["accepted"] for r in requests),
            sum(len(r["output"]) for r in requests),
            *(sum(s[k] for s in shapes) for k in ("L", "P", "H")), sum(d[3] for d in choices),
            busy(ref, "D"), busy(ref, "V"), sum(s["fallback"] for s in shapes),
            sum(s["penalty_us"] for s in shapes), busy(ref, "X"), busy(ref, "Y"))


def condition(rows, population, key, ids, refs, reused, previous):
    trials = {p: refs[t] for p, t in ids.items()}
    times = {p: ref["drain_us"] for p, ref in trials.items()}
    flags = {p: (2 if not ref["covered"] else int(times[p] == 0)) for p, ref in trials.items()}
    group = max(flags.values())
    podium = sorted(times.values())
    detail = metrics(trials.get("efficiency"))
    for policy, ref in trials.items():
        time = times[policy]
        rank = None if group else podium.index(time)+1
        rows["members.csv"].append((*key, policy, ids[policy], ref["covered"], time,
                                    *(busy(ref, k) for k in "DVXY"), SEVERITY[flags[policy]], rank))

    deltas = {}
    for p in trials:
        if p == "ar_single":
            continue
        references = ["ar_single"]
        secondary = {"efficiency": "trim", "trim": "global"}.get(p)
        if secondary in trials:
            references.append(secondary)
        for baseline in references:
            bad = max(flags[p], flags[baseline])
            difference = times[p] - times[baseline] if not bad else None
            ratio = times[baseline] / times[p] if not bad else None
            reason = []
            if flags[p]:
                reason.append("policy_"+SEVERITY[flags[p]])
            if flags[baseline]:
                reason.append("reference_"+SEVERITY[flags[baseline]])
            rows["pairs.csv"].append((*key, p, ids[p], baseline, ids[baseline], SEVERITY[bad],
                                      "|".join(reason), difference, ratio))
            deltas[p, baseline] = difference
            for scope, eligible in (("pair", True), ("common", not group and len(trials) == len(ORDER)),
                                    ("declined", detail[1])):
                if scope == "declined" and p != "efficiency":
                    continue
                count = population[scope, p, baseline]
                if not eligible:
                    continue
                count[0] += 1
                if bad:
                    count[2 if bad == 2 else 3] += 1
                else:
                    count[1] += 1
                    count[4 + (difference >= 0) + (difference > 0)] += 1
    lead = "efficiency" if "efficiency" in ids else next(p for p in ORDER if p in ids)
    rows["contrasts.csv"].append((
        ids[lead], *key, ids["ar_single"], reused, previous, SEVERITY[group],
        *(times.get(p) for p in ORDER), deltas.get(("trim", "global")),
        deltas.get(("efficiency", "trim")), deltas.get(("efficiency", "ar_single")), *detail))


def expected(cases, refs, histories):
    rows = {f: [] for f in COLUMNS}
    # total, valid, gap, zero, faster, tied, slower
    population = defaultdict(lambda: [0]*7)
    controls = {}
    for case in cases:
        for model in case["models"]:
            prefix = f"{case['id']}-{model['id']}-"
            ar = prefix + "ar_single"
            previous = controls.get(histories[ar])
            if previous is None:
                controls[histories[ar]] = ar
            for budget in case["budgets"]:
                ids = {p: prefix + p + f"-B{budget}" for p in case["policies"]}
                for name in ("efficiency", "trim"):
                    if name in ids:
                        trial = ids[name]
                        rows["quotes.csv"].extend(quotes(trial, refs[trial], budget))
                ids["ar_single"] = ar
                key = (case["id"], model["id"], budget)
                condition(rows, population, key, ids, refs, budget != case["budgets"][0], previous)
    rows["counts.csv"] = [(*key, *values) for key, values in population.items()]
    return rows
