"""Offline preparation only. No scheduling based on fixture names."""

import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.E008.fixtures import a1, barrier, gaps, roots, simple

SD = "round_robin global progress trim efficiency".split()
SEED = 80817


def bucket(name, sizes):
    return dict(id=name, kind="bucket", a=1, b=2, buckets=sizes, fallback_us=3)


def wave(n, t, models):
    rs = [roots("R", 0, "abc"), roots("S", 0, "uvw")]
    for r in rs:
        s = r["private_target"]
        r.update(depth=2, budget=3)
        r["drafts"][""] = [s[0], s[:2]]
        r["scores"] = {"": [[s[0], 900], [s[:2], 850]], s[0]: [], s[:2]: []}
    return simple(
        rs + [roots(f"L{i}", t, "z") for i in range(n)], m=9, id=f"n{n}t{t}", policies=SD, models=models
    )


def convert():
    data = json.loads(Path("experiments/E007/cases.json").read_bytes())
    for case in data["cases"]:
        for s in case["requests"]:
            s["arrival_us"] = 0
    return data["cases"]


def mixed():
    rng = random.Random(SEED)
    requests = []
    for i in range(36):
        t = (i // 18) * 5000 + (0 if i % 18 < 10 else rng.randrange(1, 36))
        size = rng.randrange(5, 10)
        text = "".join(rng.choices("abcd", k=size))
        if i % 7 == 0:
            text = text[:3] + "␃"
        r = roots(f"Q{i}", t, text)
        r.update(limit=size, depth=2, budget=3)
        for j, root in enumerate(r["drafts"]):
            paths = [text[:k] for k in range(j + 1, min(len(text), j + 2) + 1)]
            r["drafts"][root] = paths
            r["scores"][root] = [[p, 900 - 180 * k] for k, p in enumerate(paths)]
        requests.append(r)
    rng.shuffle(requests)
    return [
        simple(
            requests,
            m=4,
            id="mixed",
            x=2,
            y=3,
            budgets=[10],
            policies=SD,
            models=[bucket("bins", [1, 2, 4, 8, 16])],
        )
    ]


def configs():
    bins = [1, 2, 4, 8]
    models = [bucket("base", bins + [16]), bucket("nine", bins + [9, 16]), bucket("small", bins)]
    yield "cases", [wave(n, t, models) for n in (1, 6, 7) for t in (10, 11, 12, 19, 20)]
    budgets = wave(
        1, 11, [dict(id="fixed", kind="fixed", us=5), dict(id="exact", kind="exact", a=1, b=2), models[2]]
    )
    yield "budgets", [dict(budgets, id="sweep", m=2, budgets=[2, 4, 6])]
    yield "zero", convert()
    yield "mixed", mixed()
    split = barrier()
    split["requests"][0].update(private_target="xb", drafts={"": [], "a": [], "x": []})
    edge = [
        a1(),
        a1(13),
        barrier(),
        barrier(12),
        split,
        gaps(True),
        gaps(False),
        simple([]),
        simple([roots("Z", 9, "")]),
        simple([roots("A", 3, "z"), roots("B", 20, "")]),
        simple([roots("R", 4, "z")], m=1, models=[dict(id="fee", kind="fixed", us=3)]),
    ]
    yield (
        "edges",
        [
            dict(c, id=k)
            for c, k in zip(
                edge,
                "a1 shift barrier later private draftgap targetgap empty zeros tail first".split(),
                strict=True,
            )
        ],
    )


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for name, cases in configs():
        with (folder / (name + ".json")).open("x", encoding="utf-8") as f:
            f.write('{"cases":[\n' + ",\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n]}\n")
