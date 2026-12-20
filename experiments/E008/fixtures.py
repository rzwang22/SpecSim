"""Small synthetic inputs shared by regression probes and tests."""

import json
from pathlib import Path


def roots(name, time, text):
    return dict(
        id=name,
        arrival_us=time,
        limit=len(text),
        private_target=text,
        method="tree",
        drafts={text[:i]: [] for i in range(len(text))},
        scores={},
    )


def simple(requests, m=2, **overrides):
    case = dict(
        id="flow",
        requests=requests,
        m=m,
        d=2,
        x=0,
        y=0,
        budgets=[m],
        policies=["efficiency"],
        models=[dict(id="f", kind="fixed", us=5)],
    )
    return case | overrides


def a1(shift=0):
    return simple(
        [
            roots(k, t + shift, s)
            for k, t, s in [("R", 0, "abc"), ("S", 2, "s"), ("T", 5, "tu"), ("U", 6, "u"), ("P", 30, "p")]
        ]
    )


def raw(*cases):
    return json.dumps(dict(cases=cases), ensure_ascii=False).encode()


def inputs(file="cases"):
    return json.loads(Path("experiments/E008", file + ".json").read_bytes())["cases"]


def barrier(t=10):
    return simple([roots("R", 0, "ab"), roots("S", t, "s"), roots("T", 14, "t")], x=3, y=4)


def gaps(draft):
    t = 2 if draft else 14
    r = roots("R", 0, "ab")
    if draft:
        r["drafts"] = {}
    else:
        r.update(private_target="a", drafts={"": ["a"]}, scores={"": [["a", 900]]})
    return simple(
        [
            r,
            roots("Q", 0, "q"),
            roots("W", 1, "w"),
            roots("T", t, "t"),
            roots("Z", t, ""),
            roots("N", t + 1, "n"),
        ],
        x=3,
        y=4,
        budgets=[3],
    )


def sd(case, **options):
    from specsim.online import simulate

    return simulate(
        case["requests"],
        m=case["m"],
        selector="efficiency",
        batch_budget=case["budgets"][0],
        x=case["x"],
        y=case["y"],
        v=dict(kind="fixed", us=5),
        **options,
    )
