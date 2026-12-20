"""Reconstruct alternatives from publications, declared limits and posted prices."""
from .order_replay import ranked, check_order
from .shape_replay import rebuild_execution


def alternatives(records, nodes, budget, params, costs):
    local = ranked(records, nodes)
    order = sorted(item for items in local.values() for item in items)[:budget-len(records)]
    clipped, kept = [], []
    for item in order:
        _, _, path, rid = item
        if len(path) == params[rid]["limit"]:
            clipped.append([rid, path])
        else:
            kept.append(item)
    rate = costs["V"]
    if type(rate) is int:
        rate = dict(kind="fixed", us=rate, version=1, unit="us")
    inputs = {r["request_id"]: dict(selected=[]) for r in records}
    quotes = []
    for k in range(len(kept)+1):
        if k:
            _, _, path, rid = kept[k-1]
            inputs[rid]["selected"].append(path)
        e = rebuild_execution(rate, list(inputs.values()))
        quotes.append(dict(k=k, L=e["L"], P=e["P"], H=e["H"], V_us=e["duration_us"],
                           fallback=e["fallback"], penalty_us=e["penalty_us"],
                           step_us=sum(costs[s] for s in "DXY")+e["duration_us"]))
    return kept, dict(order=[[rid, path] for _, _, path, rid in order],
                      clipped=clipped, quotes=quotes)


def check_trim(records, nodes, budget, picks, params, costs):
    kept, evidence = alternatives(records, nodes, budget, params, costs)
    check_order(picks, [(item, 2) for item in kept])
    return dict(evidence, chosen=len(kept))


def check_efficiency(records, nodes, budget, picks, params, costs):
    from fractions import Fraction
    from .verification import EOS

    kept, evidence = alternatives(records, nodes, budget, params, costs)
    numerator = 1000 * len(records)
    ranked_quotes = []
    for k, q in enumerate(evidence["quotes"]):
        if k:
            negative, _, path, _ = kept[k-1]
            if not path.endswith(EOS):
                numerator -= negative
        q["numerator"] = numerator
        ranked_quotes.append((-Fraction(numerator, q["step_us"]), q["step_us"], k))
    chosen = min(ranked_quotes)[-1]
    check_order(picks, [(item, 2) for item in kept[:chosen]])
    return dict(evidence, chosen=chosen)
