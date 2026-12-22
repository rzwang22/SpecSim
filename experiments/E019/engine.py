"""Thin experiment adapter over the existing engine. No control from the accounting path."""

from functools import cache
from pathlib import Path
from experiments.E013.work import read, save, sha, FLOWS
from experiments.E018.matrix import config, stats, TIER
from experiments.E018.event_check import inspect
from experiments.E018.bench import DATA, prices
from experiments.E018.snapshot import expand
from specsim.priced import execute
from specsim.switching import digest

OLD = (0, 18001, 18002, 18003)
NEW = (0, 19001, 19002, 19003)
N = [s.replace("S", "N") for s in FLOWS]
ROOT = Path("results/E019")
TAU = (0, 750, 1700)


@cache
def old_prices():
    return {b: z["ticks"] for b, z in prices(expand(DATA / "cpu.gz")).items()}


def label(f, r, b, t, part="R", tag=""):
    return "-".join(map(str, [f, r, b, t, part, tag or "base"]))


def trial(f, r, b, t, lookup, tier=False, part="R", tag=""):
    extra = dict(
        secondary={f + c: dict(first_budget_us=x, period_us=y) for c, (x, y) in zip("ABCD", TIER)}
    )
    if b:
        extra.update(
            block=b, replace={"R": ("D1", "V"), "D": ("D1",), "V": ("V",)}[part], lookup=lookup
        )
    if f.startswith("N"):
        from .collect import fresh

        args = fresh(f, r, t, label(f, r, b, t, part, tag), **extra)
    else:
        args = config(
            f,
            r,
            1994,
            1994,
            t,
            term="tiered" if tier else "equal",
            case=label(f, r, b, t, part, tag),
            **extra,
        )
    raw = execute(**args)
    return raw, stats(raw, {f + c: f + c for c in "ABCD"})


def starts(raw):
    return [
        [e["step"], e["stage"], e.get("physical_key"), e["t_us"], e["duration_us"]]
        for e in raw["events"]
        if e["event"] == "start"
    ]


def frozen(base, jobs, price, tau, part):
    """Build M from the P(0) path alone. Fail closed outside the proven busy interval."""
    by_time = {}
    out = []
    last = now = 0
    cross = []
    for j, s, k, at, d in jobs:
        if s == "W":
            raise ValueError("need zero reference")
        if j != last:
            if j > 1 and base["actions"][j - 1] != base["actions"][j - 2]:
                cross.append(
                    [
                        j,
                        now,
                        sorted(i for i, p in base["people"].items() if p["first"] <= at),
                        sorted(i for i, p in base["people"].items() if p["stop"] <= at),
                        sorted(i for i, p in base["people"].items() if now < p["arrival"] <= now + tau),
                    ]
                )
                if tau:
                    out.append([j, "W", None, now, tau])
                    now += tau
            last = j
        charge = price[k] if price is not None and part in ("R", s[0]) else d
        out.append([j, s, k, now, charge])
        now += charge
        if s == "V":
            by_time[at + d] = now
    deliveries = {i: [by_time[t] for t in p["delivery"]] for i, p in base["people"].items()}
    if min(x[-1] for x in deliveries.values()) <= max(p["arrival"] for p in base["people"].values()):
        raise ValueError("membership needs rerun")
    return out, deliveries, cross


class Book:
    label = staticmethod(label)

    def __init__(self, out, prices):
        self.folder = out
        (out / "raw").mkdir(parents=True)
        self.prices = prices
        self.jobs = {}
        self.cases = {}
        self.index = []
        self.ledger = {}
        self.switch = []

    def add(self, f, r, b, t, part="R", tag="", tier=False):
        name = label(f, r, b, t, part, tag)
        if name in self.cases:
            raise ValueError(name)
        price = self.prices[b] if b else None
        raw, row = trial(f, r, b, t, price, tier, part, tag)
        if row != inspect(raw, self.ledger):
            raise ValueError("projection " + name)
        p = self.folder / "raw" / (name + ".gz")
        save(p, [raw])
        self.jobs[name] = starts(raw)
        self.cases[name] = row
        self.index.append(
            [
                name,
                len(raw["events"]),
                len(raw["registrations"]),
                sha(p),
                digest(raw["registrations"]),
                digest(row),
            ]
        )
        return row

    def finish(self):
        for name, x in self.cases.items():
            f, r, b, t, part, tag = name.split("-")
            k = label(f, r, 0, 0, tag=tag)
            base = self.cases[k]
            jobs, times, w = frozen(base, self.jobs[k], self.prices.get(int(b)), int(t), part)
            if (
                jobs != self.jobs[name]
                or times != {i: p["delivery"] for i, p in x["people"].items()}
                or any(x[h] != base[h] for h in ("path", "actions", "switches"))
                or x["idle"]
            ):
                raise ValueError("first frozen discrepancy: " + name)
            self.switch.append([name, w])
        for key, rows in dict(
            cases=self.cases.items(), jobs=self.jobs.items(), switch=self.switch, index=self.index
        ).items():
            save(self.folder / (key + ".gz"), rows)
        print(
            self.folder,
            len(self.cases),
            sum(i[1] for i in self.index),
            sum(i[2] for i in self.index),
            flush=True,
        )
