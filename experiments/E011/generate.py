"""Synthetic inputs. Each counterfactual includes the same off-path public draft table."""

from pathlib import Path
import json
import sys


def person(rid, target, candidates, cap, prefixes):
    scores = {p: [] for p in prefixes}
    scores[""] = [[p, w] for p, w in candidates.items()]
    return dict(
        id=rid,
        arrival_us=0,
        private_target=target,
        limit=len(target),
        method="tree",
        budget=cap,
        capacity=8,
        depth=max(map(len, candidates)),
        drafts={root: [path for path, _ in pairs] for root, pairs in scores.items()},
        scores=scores,
    )


def plan(a, b):
    return {r: dict(first_budget_us=f, period_us=p) for r, (f, p) in zip("AB", [a, b])}


def pair(group, key, budget, clock, *, a="ab", b="xy", score=900, **model):
    people = [person("A", a, {"a": 900}, 2, ["a", "z"]), person("B", b, {"x": score}, 2, ["x", "z"])]
    rate = dict(id="base", kind="bucket", a=1, b=2, buckets=[1, 2, 4, 8, 16], fallback_us=3)
    rate.update(model)
    return dict(
        id=key,
        study=group,
        d=2,
        x=0,
        y=0,
        m=2,
        budgets=[budget],
        models=[rate],
        requests=people,
        objectives=dict(base=clock),
    )


def matrix():
    cases = [pair("c1", "joint", 4, plan((5, 7), (12, 5)))]
    for key, b in [("shift", "xy"), ("wrong", "zy")]:
        c = pair("c2", key, 3, plan((9, 5), (9, 2)), score=700, b=b, buckets=[1, 2, 3, 4, 8, 16])
        if key == "shift":
            c["objectives"].update(swap=plan((9, 2), (9, 5)), tie=plan((9, 5), (9, 3)))
        cases.append(c)
    for key, a, last in [("fork", "abcd", 500), ("sib", "abcd", 300), ("other", "axcd", 300)]:
        c = pair("c3", key, 6, plan((7, 2), (7, 8)))
        c.update(
            models=[dict(id="base", kind="fixed", us=5)],
            requests=[
                person(
                    "A",
                    a,
                    {"a": 950, "ab": 550, "ax": 400, "abc": last},
                    4,
                    ["a", "ab", "abc", "ax", "axc"],
                ),
                person("B", "uvw", {"u": 890, "uv": 800}, 3, ["u", "uv"]),
            ],
        )
        cases.append(c)
    for key, a, b in [("gain", "ab", "xy"), ("one", "ab", "zy"), ("none", "zb", "zy")]:
        cases.append(pair("c4", key, 4, plan((15, 2), (15, 2)), a=a, b=b))
        rate = cases[-1]["models"][0]
        rate.update(a=9, b=1)
    source = Path(__file__).resolve().parents[1] / "E010/cases.json"
    for c in json.loads(source.read_bytes())["cases"]:
        if c["study"] in ("c3", "c4", "c5"):
            cases.append(dict(c, study="c5"))
    for c in cases:
        c.update(
            policies=["root_only", "trim", "efficiency", "tree_rate", "tree_guard", "deadline_tree"],
            rules=["fill", "split", "deadline"],
            fixed=["ar_single", "efficiency", "deadline_tree"],
        )
        if c["id"] in ("joint", "long"):
            c["rules"].extend(["first_only", "split_guard"])
    mixed = cases[-1]
    cases.append(
        dict(
            mixed,
            id="scan",
            study="sensitivity",
            models=[mixed["models"][1]],
            rules=["fill", "deadline"],
            fixed=[],
            policies=["root_only", "trim", "efficiency", "deadline_tree"],
            objectives={
                f"F{f}": {r["id"]: dict(first_budget_us=f, period_us=20) for r in mixed["requests"]}
                for f in [35, 39, 41, 44, 45, 49, 50]
            },
        )
    )
    return dict(version=4, cases=cases)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(matrix(), ensure_ascii=False, indent=2) + "\n")
