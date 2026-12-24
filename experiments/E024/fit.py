"""Training uses only the E023 calibration cohort. Scores and times in rational ns."""

from fractions import Fraction as F
from functools import cache
from collections import defaultdict
from experiments.E023.integrity import ROOT, same, check, one, exact, wire
from experiments.E023.plan import population
from .strict import historical


def search(p, values):
    grid = []
    for t in sorted({0, min(p) - 1, *p}):
        keep = [v for price, v in zip(p, values, strict=True) if price > t]
        grid.append([t, len(keep), str(sum(keep))])
    score = max(F(item[2]) for item in grid)
    return grid, [k for k, n, v in grid if F(v) == score]


def calibrate(prices, extrema):
    data = population()
    same(sorted(prices), sorted(data), "coverage")
    labels = sorted(data)
    rows = {}
    groups = defaultdict(list)
    p = []
    fixed = []
    reverse = []
    for f in labels:
        i, l = data[f]
        key = ",".join(str(z[k]) for z in (i, l) for k in ("d", "v"))
        groups[key].append(f)
        a, b, h, r = prices[f]
        p.append(l["t"] - i["t"])
        fixed.append(b - a)
        reverse.append((r - h) if p[-1] > 0 else (h - r))
        rows[f] = dict(
            p=p[-1], group=key, w=list(map(str, prices[f])), d=str(F(fixed[-1] + reverse[-1], 2))
        )
    gains = [F(row["d"]) for row in rows.values()]
    grid, best = search(p, gains)
    theta = max(best)
    t = {"I": dict.fromkeys(labels, "IT"), "L": dict.fromkeys(labels, "L"), "C": {}}
    for a, k in (("H", 0), ("T", theta)):
        t[a] = {f: "IT" if x["p"] > k else "L" for f, x in rows.items()}
    profile = {}
    for k, fs in sorted(groups.items()):
        d = sum(F(rows[f]["d"]) for f in fs)
        action = "IT" if d > 0 else "L"
        t["C"].update(dict.fromkeys(fs, action))
        profile[k] = dict(
            n=len(fs), d=str(d), C=action, **{a: sum(t[a][f] == "IT" for f in fs) for a in "HT"}
        )
    return dict(
        rows=rows,
        grid=grid,
        best=best,
        theta=theta,
        range=extrema,
        tables=t,
        groups=profile,
        ablations=[max(search(p, v)[1]) for v in [fixed, reverse]],
        gain={
            a: str(sum(F(rows[f]["d"]) for f, v in table.items() if v == "IT"))
            for a, table in t.items()
        },
    )


@cache
def train():
    historical(ROOT / "cpu")
    cells = {}
    for session in exact(ROOT / "schedule.gz", 8):
        s = session["session"]
        for spec in session["blocks"]:
            b = spec["seed"]
            z = one(ROOT / f"cpu/s{s}/{b}.gz")
            for j, (r, (f, a, n)) in enumerate(zip(z["runs"], spec["order"], strict=True)):
                same(
                    [r["uid"], r["category"], r["arm"], r["body"]["rep"], r["chosen"]],
                    [[s, b, z["attempt"], j], f, a, n, spec["tables"][a][f]],
                    "calibration",
                )
                k = (s, f, a, n)
                check(k not in cells, "duplicate")
                cells[k] = r["window"][-1] - r["window"][0]
    check(len(cells) == 5888, "E023 windows")
    means = {
        f: [sum(F(cells[s, f, a, 0] + cells[s, f, a, 1], 2) for s in range(1, 9)) / 8 for a in "ILHR"]
        for f in population()
    }
    return calibrate(means, [min(cells.values()), max(cells.values())])


def validate(other):
    same(train(), other, "production training")


if __name__ == "__main__":
    from pathlib import Path
    from .train_ref import validate as verify

    x = train()
    verify(x)
    Path("results/E024/training.json").write_bytes(wire(x) + b"\n")
    print(x["theta"], x["ablations"], x["gain"], x["groups"], x["range"])
