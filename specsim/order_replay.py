"""Selection checks on published records only."""


# Auditing uses monotonic path scores, not the executable frontier.
def ranked(records, nodes):
    """Sorted legal prefixes per request. Equal-score ancestors sort first."""
    by_request = {}
    for arrival, row in enumerate(records):
        rid = row["request_id"]
        items = [(-n["score"], arrival, n["path"], rid) for n in nodes[rid] if n["score"]]
        by_request[rid] = sorted(items)[: row["cap"] - 1]
    return by_request


def check_order(picks, order):
    actual = [(p["request_id"], p["path"], p["phase"]) for p in picks]
    expected = [(rid, path, phase) for (_, _, path, rid), phase in order]
    if expected != actual:
        raise ValueError("invalid batch trace: decision does not follow policy")


def check_rotation(records, nodes, budget, picks):
    local = ranked(records, nodes)
    turns = sorted((rank, item[1], item) for items in local.values() for rank, item in enumerate(items))
    check_order(picks, [(entry, 2) for _, _, entry in turns[: budget - len(records)]])


def check_highest(records, nodes, budget, picks):
    local = ranked(records, nodes)
    order = sorted(entry for group in local.values() for entry in group)
    check_order(picks, [(entry, 2) for entry in order[: budget - len(records)]])


def check_progress(records, nodes, budget, picks):
    groups = ranked(records, nodes)
    room = budget - len(records)
    scheduled, rest = [], []
    # Stable sorting retains the original arrival order for tied goals.
    for row in sorted(records, key=lambda r: -r["goal"]):
        local = groups[row["request_id"]]
        count, score = 0, 0
        for entry in local[: min(row["phase_cap"], room)]:
            if score >= row["goal"]:
                break
            score -= entry[0]  # rank key is negative path score
            count += 1
        scheduled.extend((entry, 1) for entry in local[:count])
        room -= count
        rest.extend(local[count:])
    scheduled.extend((entry, 2) for entry in sorted(rest)[:room])
    check_order(picks, scheduled)
