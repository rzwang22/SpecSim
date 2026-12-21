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


def distributions(view, name):
    """Generate closed local trees first. No joint collapse by total row count."""
    from itertools import combinations, product
    from .selection import highest

    room = view.budget - len(view.offers)
    if room < 0:
        raise ValueError("root budget")
    if name == "root_only":
        yield ()
        return
    if name == "efficiency":
        kept = ()
        yield kept
        by_id = {o.request_id: o for o in view.offers}
        for p in highest(view):
            n = p.option.node
            o = by_id[n.request_id]
            if len(n.path) - len(o.root) < o.remaining:
                kept += (p.option,)
                yield kept
        return
    if name not in RULES:
        raise ValueError("tree rule")
    menus = []
    for o in view.offers:
        valid = sorted(
            (
                a
                for a in o.options
                if a.score > 0
                and len(a.node.path) - len(o.root) < o.remaining
                and "␃" not in a.node.path[len(o.root) :]
            ),
            key=lambda a: (len(a.node.path), a.node.path),
        )
        local = []
        for k in range(min(room, o.cap - 1, len(valid)) + 1):
            for subset in combinations(valid, k):
                paths = {o.root} | {x.node.path for x in subset}
                if all(x.node.path[:-1] in paths for x in subset):
                    local.append(subset)
        menus.append(local)
    for parts in product(*menus):
        if sum(map(len, parts)) <= room:
            yield sum(parts, ())


def select_vectors(name, view, curve, h, *, reverse_quotes=False, force=None, base_override=None):
    """Small forests with arbitrary member-vector prices. Public state only."""
    from functools import cmp_to_key

    n = len(view.members)
    if not n or len(h) != n or view.t_D <= view.t0:
        raise ValueError("draft boundary")
    c0 = view.t_D + curve.bill(h, (1,) * n).ticks
    g = view.t_D - view.t0 + curve.minimum
    if base_override is not None:
        c0, g = base_override
    people = {m.request_id: m for m in view.members}
    order = tuple(people)
    if tuple(o.request_id for o in view.offers) != order:
        raise ValueError("member order")

    def evaluate(chosen):
        counts = dict.fromkeys(order, 1)
        ids = []
        key = []
        score = 0
        for a in chosen:
            rid, p = a.node.request_id, a.node.path
            counts[rid] += 1
            m = people[rid]
            ids.append([rid, p])
            key.append([m.rank, len(p) - m.c, p])
            if a.node.token != "␃":
                score += a.score
        r = tuple(counts.values())
        q = curve.bill(h, r)
        c = view.t_D + q.ticks
        protected = [m.request_id for m in view.members if m.h and c <= m.due(1)]
        urgent = [
            j
            for j, (rid, p) in enumerate(ids)
            if rid in protected and people[rid].due(len(p) - people[rid].c + 1) < c0 + g
        ]
        return dict(
            ids=ids,
            key=key,
            r=list(r),
            k=len(chosen),
            C=c,
            T=c - view.t0,
            N=n * 1000 + score,
            M=sum(m.h for m in view.members) - len(protected),
            W=sum(chosen[j].score for j in urgent),
            protected=protected,
            urgent=urgent,
            V=q.ticks,
            S=q.S,
            source=q.source,
        )

    def difference(a, b):
        if name in ("tree_guard", "deadline_tree") and a["M"] != b["M"]:
            return "M", b["M"] - a["M"]
        if name == "deadline_tree" and a["W"] != b["W"]:
            return "W", a["W"] - b["W"]
        delta = a["N"] * b["T"] - b["N"] * a["T"]
        if delta:
            return "ratio", delta
        for k in ("T", "k"):
            if a[k] != b[k]:
                return k, b[k] - a[k]
        return "canonical", int(a["key"] < b["key"]) - int(a["key"] > b["key"])

    sets = list(distributions(view, name))
    if reverse_quotes:
        sets.reverse()
    options = [(evaluate(s), s) for s in sets]
    options.sort(key=cmp_to_key(lambda a, b: -difference(a[0], b[0])[1]))
    reps = {}
    for row, _ in options:
        reps.setdefault(tuple(row["r"]), row)
    win, items = options[0]
    reason, gap = difference(win, options[1][0]) if len(options) > 1 else ("only", 0)
    if force is not None:
        ok = [p for p in options if p[0]["ids"] == force]
        if len(ok) != 1:
            raise ValueError("illegal forced choice")
        win, items = ok[0]
        reason, gap = "forced", 0
    return [Pick(a, 2) for a in items], dict(
        order=list(order),
        H=list(h),
        C0=c0,
        g=g,
        H0=c0 + g,
        t0=view.t0,
        t_D=view.t_D,
        count=len(options),
        representatives=[reps[x] for x in sorted(reps)],
        winner=win,
        runner=options[1][0] if len(options) > 1 else None,
        reason=reason,
        gap=gap,
    )
