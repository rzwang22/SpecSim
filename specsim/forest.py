"""Public timed forest, created only after successful joint publication."""

from dataclasses import asdict, dataclass

from .budget import View, Pick

RULES = ("root_only", "tree_rate", "tree_guard", "deadline_tree")


@dataclass(frozen=True, slots=True)
class MemberTime:
    request_id: str
    rank: int
    s: int
    F: int
    P: int
    c: int
    h: bool

    def due(self, offset):
        return self.s + self.F + (self.c + offset - 1) * self.P


@dataclass(frozen=True, slots=True)
class Forest(View):
    t0: int
    t_D: int
    members: tuple[MemberTime, ...]


def frame(view, prices):
    n = len(view.offers)
    if not n or n > view.budget or view.t_D != view.t0 + prices.d:
        raise ValueError("invalid draft boundary")
    overhead = prices.x + prices.y
    c0 = view.t_D + overhead + prices.quote((1,) * n).duration_us
    g = prices.d + overhead + prices.quote((1,)).duration_us
    return dict(
        t0=view.t0, t_D=view.t_D, C0=c0, g=g, H0=c0 + g, members=[asdict(p) for p in view.members]
    )


def option(view, prices, base, chosen):
    counts = {o.request_id: 1 for o in view.offers}
    for item in chosen:
        counts[item.node.request_id] += 1
    v = prices.quote(tuple(counts.values()))
    c = view.t_D + prices.x + v.duration_us + prices.y
    if c - view.t0 < base["g"]:
        raise ValueError("single-root lower bound violated")
    protected = {p.request_id: p for p in view.members if p.h and c <= p.due(1)}
    urgent = 0
    for item in chosen:
        p = protected.get(item.node.request_id)
        if p and p.due(len(item.node.path) - p.c + 1) < base["H0"]:
            urgent += item.score
    return dict(
        k=len(chosen),
        ids=[[a.node.request_id, a.node.path] for a in chosen],
        rows=list(counts.values()),
        L=v.L,
        physical_rows=v.P,
        padding=v.P - v.L,
        fallback=v.fallback,
        penalty_us=v.penalty_us,
        V_us=v.duration_us,
        C=c,
        T=c - view.t0,
        M=sum(p.h for p in view.members) - len(protected),
        W=urgent,
        N=1000 * len(counts) + sum(a.score for a in chosen),
    )


def pack(view, room, urgent, stats):
    """Postorder subtree knapsack. Values minimize (-W, -score, canonical sequence)."""
    empty = (0, 0, ())

    def merge(left, right, limit):
        out = {}
        for a, (w, q, keys) in left.items():
            for b, (other, more, added) in right.items():
                if a + b > limit:
                    continue
                state = (w + other, q + more, tuple(sorted(keys + added)))
                if a + b not in out or state < out[a + b]:
                    out[a + b] = state
        if stats is not None:
            stats["states"] += len(out)
        return out

    joint = {0: empty}
    for o in view.offers:
        limit = min(room, o.cap - 1)
        if not limit:
            continue
        children = {}
        for item in o.options:
            relative = item.node.path[len(o.root) :]
            if item.score > 0 and len(relative) < o.remaining and "␃" not in relative:
                children.setdefault(item.node.path[:-1], []).append(item)
        # The complete tree has already passed the publisher's identity and mass checks.
        subtrees = {}
        for parent in sorted(children, key=len, reverse=True):
            table = {0: empty}
            for item in children[parent]:
                path = item.node.path
                key = (o.arrival, len(path) - len(o.root), path)
                yes = {1: (-item.score if key in urgent else 0, -item.score, (key,))}
                if path in subtrees:
                    yes = merge(yes, subtrees.pop(path), limit)
                yes[0] = empty
                table = merge(table, yes, limit)
            subtrees[parent] = table
        joint = merge(joint, subtrees.get(o.root, {0: empty}), room)
    return joint


def prefer(name, a, b):
    if name != "tree_rate" and a["M"] != b["M"]:
        return a["M"] < b["M"]
    if name == "deadline_tree" and a["W"] != b["W"]:
        return a["W"] > b["W"]
    product = a["N"] * b["T"] - b["N"] * a["T"]
    return product > 0 if product else (a["T"], a["k"]) < (b["T"], b["k"])


def select(name, view, prices, *, stats=None, reverse_quotes=False):
    if name not in RULES:
        raise ValueError("unsupported forest rule")
    base = frame(view, prices)
    best = option(view, prices, base, ())
    choices = [best]
    chosen = ()
    if stats is not None:
        stats.update(states=1)
    if name != "root_only":
        room = min(
            view.budget - len(view.offers), sum(min(len(o.options), o.cap - 1) for o in view.offers)
        )
        by_key = {
            (o.arrival, len(item.node.path) - len(o.root), item.node.path): item
            for o in view.offers
            for item in o.options
        }
        clocks = {m.rank: m for m in view.members}
        # The tariff depends only on the sum. Quote a feasible distribution
        # for each k, then quote the exact selected member rows for the record.
        if room:
            plans = pack(view, room, (), stats)
            cache = {frozenset(): plans}
            for k in sorted(plans, reverse=reverse_quotes):
                if not k:
                    continue
                feasible = tuple(by_key[key] for key in plans[k][-1])
                row = option(view, prices, base, feasible)
                if name == "deadline_tree":
                    urgent = frozenset(
                        key
                        for key in by_key
                        if (m := clocks[key[0]]).h
                        and row["C"] <= m.due(1)
                        and m.due(key[1] + 1) < base["H0"]
                    )
                    if urgent not in cache:
                        cache[urgent] = pack(view, room, urgent, stats)
                    feasible = tuple(by_key[key] for key in cache[urgent][k][-1])
                    row = option(view, prices, base, feasible)
                choices.append(row)
                if prefer(name, row, best):
                    best, chosen = row, feasible
    choices.sort(key=lambda row: row["k"])
    return [Pick(item, 2) for item in chosen], dict(base, choices=choices, chosen=best["k"])
