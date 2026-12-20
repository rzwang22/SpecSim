"""Independent checks on a published pool and the ensuing ordered batch decision."""


def known_policy(name):
    if name == "custom":
        return True
    from .selection_audits import AUDITS, PRICED_AUDITS
    return name in AUDITS or name in PRICED_AUDITS


def check_scores(root, nodes):
    """Each edge consumes mass from its parent. Scores are already path scores."""
    residual = {root: 1000}
    previous = root
    for node in nodes:
        path, score = node["path"], node["score"]
        if (type(score) is not int or not 0 <= score <= 1000 or path <= previous
                or path[:-1] not in residual or score > residual[path[:-1]]):
            raise ValueError("invalid batch trace: score, order or parent mass")
        residual[path[:-1]] -= score
        residual[path] = score
        previous = path


def rebuild_selection(picks, producer, policy, budget, nodes, params, requests, ordinal, costs):
    """Reconstruct all redundant decision fields from publication and pick identities.

    Only the ordered (request_id, node_id, phase) triples are choices. The caller
    compares the complete reconstructed record with strict JSON type equality.
    """
    if not isinstance(picks, list) or len(nodes) + len(picks) > budget:
        raise ValueError("invalid batch trace: batch row limit or pick sequence")
    # Arrival order, even if a later arrival took the first slot.
    nodes = {rid: nodes[rid] for rid in params if rid in nodes}
    allocations, index, selected = {}, {}, {}
    for rid in nodes:
        spec = params[rid]
        index[rid] = {node["node_id"]: node for node in nodes[rid]}
        selected[rid] = {}
        allocations[rid] = dict(request_id=rid, root=requests[rid]["output"],
                                round_id=ordinal[rid], producer=producer, cap=spec["budget"],
                                goal=spec["goal"], phase_cap=spec["phase_cap"],
                                candidates=list(index[rid]), selected=[], rows=1, score=0,
                                phase_left=spec["goal"], final_left=spec["goal"])

    rebuilt = []
    previous = 1
    for pick in picks:
        rid, phase = pick["request_id"], pick["phase"]
        node = index[rid][pick["node_id"]]
        path, score = node["path"], node["score"]
        row = allocations[rid]
        if (type(phase) is not int or not previous <= phase <= 2
                or (phase == 1 and len(row["selected"]) >= row["phase_cap"])
                or row["rows"] >= row["cap"] or not score or path in selected[rid]
                or (path[:-1] != row["root"] and path[:-1] not in selected[rid])):
            raise ValueError("invalid batch trace: ineligible pick or phase")
        previous = phase
        selected[rid][path] = node["node_id"]
        row["selected"].append(node["node_id"])
        row["rows"] += 1
        row["score"] += score
        row["final_left"] = max(0, row["goal"] - row["score"])
        if phase == 1:
            row["phase_left"] = row["final_left"]
        rebuilt.append(dict(request_id=rid, round_id=ordinal[rid], producer=producer,
                            node_id=node["node_id"], path=path, score=score, phase=phase))

    records = list(allocations.values())
    from .selection_audits import AUDITS, PRICED_AUDITS
    details = {}
    if policy in PRICED_AUDITS:
        details["analysis"] = PRICED_AUDITS[policy](records, nodes, budget, rebuilt, params, costs)
    elif policy != "custom":
        AUDITS[policy](records, nodes, budget, rebuilt)
    rows = sum(r["rows"] for r in records)
    return dict(picks=rebuilt, allocations=records, rows=rows, idle=budget - rows,
                score=sum(r["score"] for r in records), **details), selected
