"""The controlled factorial input. No target-dependent assignment of public budgets."""

import json
from pathlib import Path
import sys


def terms(f, p=5):
    return dict(first_budget_us=f, period_us=p)


def empty(name, text="a", at=0):
    roots = {text[:i]: [] for i in range(len(text))}
    return dict(
        id=name,
        arrival_us=at,
        private_target=text,
        limit=len(text),
        method="tree",
        drafts=roots,
        scores=roots.copy(),
    )


def flow(study, name, requests, **profiles):
    return dict(
        study=study,
        id=name,
        m=4,
        budgets=[8],
        d=2,
        x=0,
        y=0,
        requests=requests,
        policies=["trim", "efficiency"],
        objectives=profiles,
        models=[dict(id="base", kind="bucket", a=1, b=2, buckets=[1, 2, 4, 8, 16], fallback_us=3)],
    )


def matrix():
    def legacy(group):
        src = Path(__file__).resolve().parents[1] / "E009" / (group + ".json")
        (case,) = json.loads(src.read_bytes())["cases"]
        return dict(case, study=group, policies=["trim", "efficiency"])

    def fixed(people, f, p):
        return {r["id"]: terms(f, p) for r in people}

    def first(rid, f):
        return {r: terms(f if r == rid else 20) for r in "ABCD"}

    strict = dict(first("A", 5), A=terms(5, 6))
    single = [empty(r) for r in "ABCD"]
    cases = [
        flow(
            "c1",
            "four",
            single,
            equal=first("A", 11),
            tight=first("A", 6),
            tail=first("D", 6),
            wide=fixed(single, 10**6, 10**6),
        )
    ]
    wave = [empty(r, at=5) for r in "BCD"]
    cases.append(
        flow(
            "c2", "resident", [empty("A", "ab"), *wave], relaxed=dict(strict, A=terms(5, 11)), strict=strict
        )
    )
    long = dict(
        empty("A", "abc"),
        drafts={"": ["a"], "a": [], "ab": []},
        scores={"": [["a", 900]], "a": [], "ab": []},
    )
    cases.append(flow("c2", "multiple", [long, *wave], strict=strict))
    for name in ("tree", "empty", "private"):
        people = []
        for r in "ABCD":
            person = empty(r, "xb" if name == "private" and r == "A" else "ab")
            draft = name != "empty"
            person.update(
                depth=1,
                budget=2,
                drafts={"": ["a"] if draft else [], "a": [], "x": []},
                scores={"": [["a", 900]] if draft else [], "a": [], "x": []},
            )
            people.append(person)
        cases.append(flow("c3", name, people, tight=first("A", 6)))
    old = legacy("c4")
    old["objectives"] = dict(long=dict(fixed(old["requests"], 19, 19), L=terms(40)))
    cases.append(old)
    mixed = legacy("c5")
    people = sorted(mixed["requests"], key=lambda s: s["arrival_us"])
    mixed["objectives"] = dict(
        wide=fixed(people, 10**6, 10**6),
        uniform=fixed(people, 40, 20),
        tiered={r["id"]: terms(60, 24) if i % 2 else terms(18, 12) for i, r in enumerate(people)},
    )
    mixed["models"].append(dict(mixed["models"][0], id="no4", buckets=[1, 2, 8, 16]))
    cases.append(mixed)
    fee = flow("fee", "cost", single[:3], wide=fixed(single[:3], 10**6, 10**6))
    fee.update(models=mixed["models"], x=2, y=3)
    cases.append(fee)
    for c in cases:
        c["rules"] = [
            "fill",
            *({"cap": n} for n in range(1, c["m"])),
            "split",
            "split_guard",
            "first_only",
            "deadline",
        ]
    return dict(version=3, cases=cases)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(matrix(), indent=2, ensure_ascii=False) + "\n")
