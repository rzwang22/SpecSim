"""Small public gap example through the frozen E010 protocol."""

import json
from pathlib import Path
import sys


def doc(f=1, full=False):
    people = [
        dict(
            id=k,
            arrival_us=0,
            private_target="z" if k == "B" or full else "",
            limit=1,
            method="tree",
            drafts={"": []},
        )
        for k in "AB"
    ]
    terms = {k: dict(first_budget_us=f, period_us=2) for k in "AB"}
    flow = dict(
        id="pending",
        study="a0",
        m=1,
        budgets=[1],
        d=2,
        x=0,
        y=0,
        requests=people,
        models=[dict(id="fixed", kind="fixed", us=5)],
        policies=["trim"],
        objectives={"trial": terms},
        rules=["deadline"],
    )
    return dict(version=3, cases=[flow])


if __name__ == "__main__":
    from specsim.e010 import run
    import csv

    tmp = Path(sys.argv[1])
    for f, full in [(1, False), (5, False), (6, False), (1, True)]:
        p = tmp / f"{f}-{full}"
        cfg = p.with_suffix(".json")
        cfg.write_text(json.dumps(doc(f, full)))
        run(cfg, p)
        with (p / "slo_requests.csv").open() as src:
            for r in csv.DictReader(src):
                if "ar_single" in r["case_id"]:
                    print(
                        f,
                        full,
                        *(
                            r[k] or "null"
                            for k in (
                                "request_id",
                                "state",
                                "prefix_ok",
                                "overdue_pending",
                                "count",
                                "ttft_us",
                            )
                        ),
                    )
