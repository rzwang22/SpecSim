"""The executor receives a single locked rule. Read counts are observed, never inferred."""

from dataclasses import dataclass
from types import MappingProxyType
from experiments.E021.mapping import N, digest
from experiments.E013.backend import forward_timer
from experiments.E020.wall import flow


@dataclass(frozen=True, slots=True)
class Table:
    data: MappingProxyType
    sha: str

    def __init__(self, records):
        pairs = list(records.items() if hasattr(records, "items") else records)
        values = dict(pairs)
        if (
            len(pairs) != 8
            or set(values) != set(N)
            or any(a not in ("L", "IT") for a in values.values())
        ):
            raise ValueError("policy domain")
        d = {f: values[f] for f in N}
        object.__setattr__(self, "data", MappingProxyType(d))
        object.__setattr__(self, "sha", digest(d))


def direct(label, read):
    return read(label)


def bind(label, table, clock, pick=direct):
    start = clock()
    log = []
    opened = True

    def read(category):
        if not opened or log or type(category) is not str or category != label or category not in N:
            raise ValueError("unauthorized or repeated table read")
        value = table.data[category]
        log.append([category, value])
        return value

    try:
        choice = pick(label, read)
    finally:
        opened = False
    if log != [[label, choice]]:
        raise ValueError("read receipt")
    end = clock()
    if type(start) is not int or type(end) is not int or not 0 <= start <= end:
        raise ValueError("clock")
    return choice, dict(
        category=label, chosen=choice, table=table.sha, entry=[start, end], reads=log, lookups=len(log)
    )


def simulate(content, label, case, table, pick=direct):
    from experiments.E019.collect import fresh
    from experiments.E018.inputs import TIER
    from experiments.E018.matrix import stats
    from specsim.priced import execute

    selected, stamp = bind(label, table, lambda: 0, pick)
    terms = {content + c: dict(first_budget_us=a, period_us=b) for c, (a, b) in zip("ABCD", TIER)}
    raw = execute(**fresh(content, selected, 0, case, secondary=terms))
    return stamp, raw, stats(raw, {content + c: content + c for c in "ABCD"})


def measure(content, label, rep, den, ids, call, table, timers, pick=direct):
    first = True

    def clock():
        nonlocal first
        if first:
            first = False
            return start[0]
        return timers.wall()

    timers.windows = []
    context = forward_timer.set(timers)
    try:
        start = timers.open()
        rule, evidence = bind(label, table, timers.wall, pick)
        body = flow(content, rule, rep, den, ids, call, clock)
        whole = timers.close(start)
    finally:
        forward_timer.reset(context)
    return dict(evidence, body=body, window=whole, forwards=timers.windows)
