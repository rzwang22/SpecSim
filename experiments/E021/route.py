"""Locked policy selection at the public stream boundary."""

from types import MappingProxyType
from dataclasses import dataclass
from itertools import product
from .mapping import N, ARMS, freeze, digest


@dataclass(frozen=True, slots=True)
class Router:
    table: MappingProxyType

    def __init__(self, pairs):
        r = list(pairs.items()) if hasattr(pairs, "items") else list(pairs)
        d = dict(r)
        if len(d) != len(r) or set(d) != set(N) or any(a not in ARMS[1:] for a in d.values()):
            raise ValueError("map domain")
        object.__setattr__(self, "table", MappingProxyType(d))

    def __call__(self, category):
        if type(category) is not str:
            raise ValueError("category")
        try:
            return self.table[category]
        except KeyError as exc:
            raise ValueError("unknown category") from exc


def enter(arm, category, router):
    if arm in ARMS:
        return arm
    if arm != "H":
        raise ValueError("arm")
    selected = router(category)
    if selected not in ARMS[1:]:
        raise ValueError("route")
    return selected


def simulate(content, arm, category, router=None):
    from experiments.E019.collect import fresh
    from experiments.E018.inputs import TIER
    from experiments.E018.matrix import stats
    from specsim.priced import execute

    if router is None:
        router = Router(freeze()["two"])
    chosen = enter(arm, category, router)
    stamp = dict(arm=arm, category=category, chosen=chosen, lookups=int(arm == "H"), fee=0)
    case = content + "-" + arm
    terms = {content + c: dict(first_budget_us=a, period_us=b) for c, (a, b) in zip("ABCD", TIER)}
    raw = execute(**fresh(content, chosen, 0, case, secondary=terms))
    return stamp, raw, stats(raw, {content + c: content + c for c in "ABCD"})


def matrix(out):
    from experiments.E013.work import save, sha
    from experiments.E018.event_check import inspect

    route = Router(freeze()["two"])
    records = {}
    (out / "raw").mkdir()
    for f, arm in product(N, (*ARMS, "H")):
        case = f + "-" + arm
        stamp, raw, x = simulate(f, arm, f, route)
        if x != inspect(raw, {}):
            raise ValueError("event projection")
        key = [
            (e["stage"], e["physical_key"], e["t_us"], e["duration_us"])
            for e in raw["events"]
            if e["event"] == "start"
        ]
        if arm == "H" and records[f + "-" + stamp["chosen"]][1:3] != [x, key]:
            raise ValueError(case)
        file = out / "raw" / (case + ".gz")
        save(file, [raw])
        records[case] = [
            stamp,
            x,
            key,
            len(raw["events"]),
            len(raw["registrations"]),
            digest(raw["registrations"]),
            sha(file),
        ]
    save(out / "simulation.gz", records.items())
    return records
