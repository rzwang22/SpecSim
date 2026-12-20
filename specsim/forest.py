"""Public timed forest, created only after successful joint publication."""

from dataclasses import asdict, dataclass

from .budget import View

RULES = ("root_only",)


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


def select(name, view, prices):
    if name not in RULES:
        raise ValueError("unsupported forest rule")
    base = frame(view, prices)
    choices = [option(view, prices, base, ())]
    return [], dict(base, choices=choices, chosen=0)
