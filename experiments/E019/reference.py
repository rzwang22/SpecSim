"""Standard-library input oracle. Independent inputs to the original integer microsteps."""

from functools import cache
from pathlib import Path
import json
from experiments.E014.reference import (
    RESULT,
    pack,
    rows as rows,
    unique as unique,
    check as check,
    same as same,
)
from experiments.E016.reference import digest as digest
from experiments.E016.reference import derive, compare, TEXT, SIZE, Y, POOL
from experiments.E018.reference import Invoice, describe, CODES
from experiments.E017.reference import Schedule

DATA = RESULT / "E019"
PLAN = json.loads(Path(__file__).with_name("plan.json").read_bytes())
S = tuple(f"S0{i}" for i in range(1, 9))
N = tuple(f"N0{i}" for i in range(1, 9))
A = ("A", "L", "IT")
OLD = (0, 18001, 18002, 18003)
NEW = (0, 19001, 19002, 19003)
TIERS = ((7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000))


@cache
def inputs():
    text = {**TEXT, **PLAN["prompts"]}
    codes = CODES.copy()
    sizes = SIZE.copy()
    targets = Y.copy()
    pools = POOL.copy()
    for x in rows(DATA / "trace.gz"):
        i = x["id"]
        codes[i] = dict(ids=x["ids"])
        sizes[i] = len(x["ids"])
        y = targets[i] = pack(x["tokens"])
        for n, d in enumerate(x["draft"]):
            p = y[:n]
            pools[i, p] = {
                p + pack([e["id"]]): e["u"] // 1000 for e in sorted(d["edges"], key=lambda u: u["rank"])
            }
    return codes, (text, sizes, targets, pools)


def name(f, a, b, t, h="R", tag="base"):
    return f"{f}-{a}-{b}-{t}-{h}-{tag}"


class Cost(Invoice):
    def __init__(self, f, b, t, h, price):
        Schedule.__init__(self, ("orig", None, t), None)
        self.source = {f + c: f + c for c in "ABCD"}
        self.codes, self.corpus = inputs()
        self.tariff = dict(a=1994, b=1)
        self.lookup = price
        paid = [k for k in ("D1", "V") if b and h in ("R", k[0])]
        self.terms = dict(
            d_exec=1994,
            d_quote=1994,
            block=b or None,
            replace=paid,
            secondary={f + c: dict(first_budget_us=a, period_us=p) for c, (a, p) in zip("ABCD", TIERS)},
        )

    def header(self):
        return dict(super().header(), protocol="priced-2")


def expected(case, prices=None):
    f, a, b, t, h, tag = case.split("-")
    sched = Cost(f, int(b), int(t), h, prices)
    x, _, trace = derive(("4902", f, "tiered" if tag == "tiered" else "equal", a), case, switch=sched)
    return describe(x, trace, sched, "orig")


def verify(case, raw, prices):
    z, model = expected(case, prices)
    compare(case, raw, model)
    return z
