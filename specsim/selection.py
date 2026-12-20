"""One public decision at a time. Execution uses only eligible frontiers."""
from .budget import Pick
from .order_replay import check_highest, check_order, check_rotation, ranked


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
