"""One public decision at a time. Execution uses only eligible frontiers."""
from .budget import Pick


class Frontier:
    def __init__(self, view):
        self.offers = view.offers
        self.left = view.budget - len(view.offers)
        self.used = {o.request_id: set() for o in view.offers}
        self.picks = []

    def take(self, offers, phase):
        """Take one positive, eligible item, breaking ties by arrival then path."""
        if not self.left:
            return None
        eligible = []
        for offer in offers:
            ids = self.used[offer.request_id]
            if len(ids) >= offer.cap - 1:
                continue
            for item in offer.options:
                node = item.node
                if (item.score and node.node_id not in ids
                        and (node.parent_id is None or node.parent_id in ids)):
                    eligible.append((-item.score, offer.arrival, node.path, item))
        if not eligible:
            return None
        item = min(eligible)[-1]
        self.used[item.node.request_id].add(item.node.node_id)
        self.left -= 1
        self.picks.append(Pick(item, phase))
        return item

    def fill(self):
        while self.take(self.offers, 2):
            pass
        return self.picks


def round_robin(view):
    pool = Frontier(view)
    while pool.left:
        before = pool.left
        for offer in pool.offers:
            pool.take((offer,), 2)
        if before == pool.left:
            break
    return pool.picks


def highest(view):
    return Frontier(view).fill()


# Auditing uses monotonic path scores, not the executable frontier.
def ranked(records, nodes):
    """Sorted legal prefixes per request. Equal-score ancestors sort first."""
    by_request = {}
    for arrival, row in enumerate(records):
        rid = row["request_id"]
        items = [(-n["score"], arrival, n["path"], rid) for n in nodes[rid] if n["score"]]
        by_request[rid] = sorted(items)[:row["cap"] - 1]
    return by_request


def check_order(picks, order):
    actual = [(p["request_id"], p["path"], p["phase"]) for p in picks]
    expected = [(rid, path, phase) for (_, _, path, rid), phase in order]
    if expected != actual:
        raise ValueError("invalid batch trace: decision does not follow policy")


def check_rotation(records, nodes, budget, picks):
    local = ranked(records, nodes)
    turns = sorted((rank, item[1], item) for items in local.values()
                   for rank, item in enumerate(items))
    check_order(picks, [(entry, 2) for _, _, entry in turns[:budget - len(records)]])


def check_highest(records, nodes, budget, picks):
    local = ranked(records, nodes)
    order = sorted(entry for group in local.values() for entry in group)
    check_order(picks, [(entry, 2) for entry in order[:budget - len(records)]])
