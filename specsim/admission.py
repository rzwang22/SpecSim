"""Admission rules have no access to the scheduler, requests or event source."""

from collections import Counter
from dataclasses import dataclass

from .pricing import Prices


@dataclass(frozen=True, slots=True)
class Snapshot:
    time: int
    m: int
    r: int
    q: int
    prior: tuple[int, ...]
    ar: bool
    prices: Prices

    @property
    def u(self):
        return min(self.q, self.m - self.r)

    @property
    def minimum(self):
        return int(self.r == 0)


@dataclass(frozen=True, slots=True)
class Action:
    a: int
    lower: int
    offers: tuple = ()


def fill(view, cap):
    return Action(view.u, view.minimum)


def cap(view, c):
    if view.r > c:
        raise ValueError("admission cap exceeded by survivors")
    return Action(min(view.q, c-view.r), view.minimum)


def root_quote(view, n):
    if n == 0:
        return dict(L=0, P=0, fallback=False, penalty_us=0, V_us=0, G=0)
    prices = view.prices
    v = prices.quote((1,)*n)
    overhead = 0 if view.ar else prices.d + prices.x + prices.y
    return dict(L=n, P=v.P, fallback=v.fallback, penalty_us=v.penalty_us,
                V_us=v.duration_us, G=overhead + v.duration_us)


def offers(view, lower):
    records = []
    for a in range(view.minimum, view.u + 1):
        current = root_quote(view, view.r + a)
        later = root_quote(view, view.u - a)
        records.append(dict(a=a, eligible=a >= lower, current=current, later=later,
                            J=current["G"] + later["G"]))
    return tuple(records)


def cheapest(view, lower):
    rows = offers(view, lower)
    choice = min((o["J"], -o["a"]) for o in rows if o["eligible"])
    return Action(-choice[1], lower, tuple(sorted(rows, key=lambda row: row["a"])))


def split(view, c):
    return cheapest(view, view.minimum)


def split_guard(view, c):
    position = max((i for i, n in enumerate(view.prior, 1) if n), default=0)
    return cheapest(view, max(view.minimum, position))


@dataclass(frozen=True, slots=True)
class Participant:
    rank: int
    s: int
    c: int
    first_budget_us: int
    period_us: int


@dataclass(frozen=True, slots=True)
class TimedSnapshot(Snapshot):
    participants: tuple[Participant, ...]


def ranked(view, *, first_only):
    rows = sorted(offers(view, view.minimum), key=lambda row: row["a"])
    for row in rows:
        a = row["a"]
        current = view.time + row["current"]["G"]
        horizon = current + row["later"]["G"]
        people = []
        for i, p in enumerate(view.participants):
            due = p.s + p.first_budget_us + p.c * p.period_us
            predicted = current if i < view.r + a else horizon
            people.append(dict(rank=p.rank, j=p.c+1, deadline_us=due, predicted_us=predicted,
                               late_us=max(0, predicted-due), scored=not first_only or not p.c))
        late = [p["late_us"] for p in people if p["scored"] and p["late_us"]]
        row.update(C=current, H=horizon, people=people,
                   score=[len(late), sum(late), horizon-view.time, -a])
    return Action(min(rows, key=lambda row: row["score"])["a"], view.minimum, tuple(rows))


def deadline(view, cap):
    return ranked(view, first_only=False)


def first_only(view, cap):
    return ranked(view, first_only=True)


TIMED = {"first_only": first_only, "deadline": deadline}
RULES = {"fill": fill, "cap": cap, "split": split, "split_guard": split_guard}


def resolve(rule, m, timed=False):
    if timed and isinstance(rule, str) and rule in TIMED:
        return rule, None, TIMED[rule]
    if callable(rule):  # injection for real-work probes, unavailable from JSON
        return "forced", None, rule
    if isinstance(rule, dict) and set(rule) == {"cap"}:
        c = rule["cap"]
        if type(c) is not int or not 1 <= c <= m:
            raise ValueError("invalid admission cap")
        if c == m:
            return "fill", None, RULES["fill"]
        if "cap" in RULES:
            return "cap", c, RULES["cap"]
    if isinstance(rule, str) and rule in RULES and rule != "cap":
        return rule, None, RULES[rule]
    raise ValueError("unknown admission rule")


class Admission:
    def __init__(self, rule, m, timed=False):
        name, self.cap, self.fn = resolve(rule, m, timed)
        self.identity = dict(rule=name, cap=self.cap)
        self.injected = callable(rule)
        self.counts = Counter()

    def decide(self, now, slots, waiting, step, ar, costs, participants=None):
        r = len(slots) - slots.count(None)
        head = waiting[:len(slots)-r]
        prior = tuple(self.counts[rid] for rid in head)
        args = now, len(slots), r, len(waiting), prior, ar, Prices.from_costs(costs)
        view = Snapshot(*args) if participants is None else TimedSnapshot(*args, participants)
        result = Action(self.fn(view), view.minimum) if self.injected else self.fn(view, self.cap)
        if (not isinstance(result, Action) or type(result.a) is not int or type(result.lower) is not int
                or not view.minimum <= result.lower <= result.a <= view.u):
            raise ValueError(f"invalid admission action for step {step} in [{view.minimum},{view.u}]")
        a = result.a
        self.counts.update(head[a:])
        return dict(decision_id=step, next_step=step, **self.identity, slots_before=slots,
                    queue=waiting, r=r, q=len(waiting), u=view.u, lower=result.lower, a=a,
                    admitted=head[:a], deferred=head[a:], prior=list(prior),
                    counts=[self.counts[rid] for rid in head], offers=list(result.offers))
