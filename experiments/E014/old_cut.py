"""Measure the lost allocation, leaving the legacy selector and price interface unchanged."""

from experiments.E013.work import DATA, read
from experiments.E012.codec import unpack
from specsim.online import simulate
from .bounds import inputs


def old():
    batch = inputs("S01")
    jobs = []
    log = simulate(
        batch,
        m=2,
        selector="tree_rate",
        forest=True,
        v=dict(kind="fixed", us=5000),
        d=4902,
        batch_budget=4,
        deadlines={x["id"]: dict(first_budget_us=14000, period_us=6000) for x in batch},
        admission="deadline",
        registrations=jobs,
    )
    r = next(e for e in log if e["event"] == "select")["analysis"]
    print(
        "old k=2 representatives",
        [
            (x["rows"], x["N"], [[i, unpack(p)] for i, p in x["ids"]])
            for x in r["choices"]
            if x["k"] == 2
        ],
    )
    print("repriced cross-product gap for omitted siblings", 2253 * 9879 - 2278 * 9613)


if __name__ == "__main__":
    old()
