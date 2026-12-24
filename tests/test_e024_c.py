import pytest
from fractions import Fraction as F
from itertools import combinations
from copy import deepcopy


def modules():
    from experiments.E024 import analysis, stats_ref

    return analysis, stats_ref


@pytest.mark.parametrize("case", ["swap", "ties", "zero", "fraction", 0, 1, 2, 3])
def test_pool(case):
    for mod in modules():
        x = [[110, 90, 120, 115, 95, 0], [90, 110, 120, 115, 95, 0]]
        if case == "swap":
            r = mod.pool(x)
            assert (r["G"], r["within"], r["bias"], r["fixed"]) == (5, -5, 10, ["I", "L"])
        elif case == "zero":
            assert mod.pool([[0] * 6])["relative"] is None
        elif case == "fraction":
            x[0][4] = F(191, 2)
            assert mod.pool(x)["G"] == F(19, 4)
        elif case == "ties":
            assert mod.pool([[0] * 6])["fixed"] == list("ILHC")
        else:
            y = [5] * 6
            y[case] = 1
            assert mod.pool([y])["fixed"] == ["ILHC"[case]] and mod.pool([y])["G"] == -4


@pytest.mark.parametrize("k", range(5))
def test_random(k):
    gap = [-8, 4, 1, 10]
    choices = list(combinations(range(4), k))
    exact = F(sum(gap[:k])) - F(sum(sum(gap[i] for i in pair) for pair in choices), len(choices))
    for module in modules():
        assert module.benefit(gap, [i < k for i in range(4)]) == exact


@pytest.mark.parametrize(
    "a,delta,expected", [("I", 60, 2), ("T", 12, 0), ("L", -36, -1), ("Q", -60, 1), ("I", -12, 0)]
)
def test_switch(a, delta, expected):
    for m in modules():
        assert m.swap([101, 102, 111, 109, 100, 4], a, delta) == expected


def toy(x, y, second="L"):
    return {
        (s, f, n): {
            a: (rule, ns)
            for a, rule, ns in zip(
                "ILHCTQ",
                ["IT", "L", "IT" if f == "a" else second, "L", "IT", "IT"],
                [100, 110, x if f == "a" else y, 108, 100, 102],
            )
        }
        for s in range(1, 7)
        for f in "ab"
        for n in (0, 1)
    }


@pytest.mark.parametrize(
    "x,y,second,want",
    [
        (70, 110, "L", [-20, 10, 10]),
        (130, 90, "L", [20, -10, 10]),
        (90, 90, "IT", [-20, 0, 0]),
        (110, 110, "IT", [20, 0, 0]),
    ],
)
def test_contrasts(x, y, second, want):
    results = []
    for mod in modules():
        v = mod.study(toy(x, y, second), {"a": "g", "b": "g"})
        h = v["contrast"]["H"]
        assert [h[k] for k in ("total", "diff", "combo")] == want
        assert h["same"] + h["diff"] == h["total"] == h["combo"] + h["resX"] - h["resT"]
        assert v["contrast"]["Q"]["total"] == 4
        results.append(v)
    assert results[0] == results[1]


@pytest.mark.parametrize(
    "kind", "negative ppm q id visited key output selection flip zero half omit".split()
)
def test_gate(kind):
    for mod in modules():
        x = mod.study(toy(130, 110), dict.fromkeys("ab", "g"))
        for a in "HC":
            x["contrast"][a].update(total=1, diff=1, combo=1)
        x["B"]["T"] = 1
        x["main"]["G"] = 1
        for v in x["half"] + x["omit"]:
            v["G"] = 1
        if kind == "negative":
            x["main"]["G"] = -1
        if kind == "half":
            x["half"][0]["G"] = 0
        if kind == "omit":
            x["omit"][2]["G"] = -1
        z = mod.gate(x, {kind: 1}, dict(flip=int(kind == "flip"), zero=int(kind == "zero")))
        assert z["valid"] == (kind not in ["key", "visited", "output", "selection", "id"])
        assert z["stable"] == (kind in ["ppm", "q"])


def test_tick_support():
    from experiments.E024 import analysis, stats_ref
    from experiments.E023.order import selected
    from experiments.E024.train_ref import train

    t = train()
    p = {
        (s, f, m): {
            a: (role[f], selected()[f][role[f]]["t"])
            for a, role in {**t["tables"], "Q": t["tables"]["L"]}.items()
        }
        for s in range(1, 7)
        for f in t["rows"]
        for m in range(2)
    }
    for module in modules():
        x = module.study(p, {k: r["group"] for k, r in t["rows"].items()})
        assert x["B"] == {"T": F(98645000, 4221), "H": F(166179994, 4221)}
        assert x["main"]["G"] == -10984
