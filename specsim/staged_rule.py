"""Only the paid interval, public widths, remaining limits and first-layer scores enter U."""


def upper(h, parents, paid, curve):
    from itertools import product, combinations

    m = len(h)
    if m not in (1, 2) or m != len(parents) or any(len(scores) > 2 for rem, scores in parents):
        raise ValueError("outside staged bound")
    # A real child needs its parent. No other non-root can coexist with the pair.
    scores = [qs if rem >= 2 else () for rem, qs in parents]
    menus = [[tuple(s) for k in range(len(q) + 1) for s in combinations(q, k)] for q in scores]
    options = [
        (tuple(1 + len(s) for s in a), sum(map(sum, a)))
        for a in product(*menus)
        if sum(map(len, a)) <= 4 - m
    ]
    for i, (rem, qs) in enumerate(parents):
        if rem >= 3:
            options.extend((tuple(1 + 2 * (i == j) for j in range(m)), 2 * q) for q in qs)
    best = [0, 1]
    for rows, mass in options:
        n = m * 1000 + mass
        t = paid + curve.bill(h, rows).ticks
        if n * best[1] > best[0] * t or (n * best[1] == best[0] * t and t < best[1]):
            best = [n, t]
    return best


def decide(rule, h, parents, curve, paid, increment, n, t):
    if increment is None:
        return None, False, "ineligible"
    cap = upper(h, parents, paid + increment, curve)
    gain = cap[0] * t > cap[1] * n
    if rule == "U":
        return cap, gain, ("opportunity" if gain else "bounded")
    return cap, rule == "F", "fixed"


class Permits:
    def __init__(self, case, plan):
        self.case = case
        self.left = {}
        if plan is None:
            return
        if type(plan) is not list or not plan:
            raise ValueError("empty grants")
        for item in plan:
            if type(item) is not dict or set(item) != {
                "case",
                "step",
                "stage",
                "members",
                "roots",
                "action",
            }:
                raise ValueError("grant schema")
            s, k, a = item["step"], item["stage"], item["action"]
            if (
                type(s) is not int
                or s < 1
                or item["case"] != case
                or k not in ("begin", "extend")
                or (type(a) is not bool if k == "extend" else a not in ("A", "D"))
                or (s, k) in self.left
            ):
                raise ValueError("invalid grant")
            self.left[s, k] = item

    def use(self, step, stage, roots, natural):
        grant = self.left.pop((step, stage), None)
        if not grant:
            return natural, None
        if grant["members"] != [r["request_id"] for r in roots] or grant["roots"] != [
            r["root"] for r in roots
        ]:
            raise ValueError("grant state")
        return grant["action"], grant
