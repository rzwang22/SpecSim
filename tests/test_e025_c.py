from copy import deepcopy
from fractions import Fraction as F
import pytest


def test_order():
    from experiments.E025.origin import schedule
    from random import Random

    a = schedule()
    assert len(a) == 660
    for s in range(6):
        nums = list(range(24))
        Random(25001 + s).shuffle(nums)
        rows = [x for x in a if x["uid"][:2] == [s + 1, "run"]]
        for k, j in enumerate(nums):
            group = rows[4 * k : 4 * k + 4]
            assert [x["mirror"] for x in group] == [0, 0, 1, 1]
            assert all(
                x["rule"] == ("A", "L", "IT")[j // 8] and x["flow"] == str(j % 8 + 1) * 4 for x in group
            )
            assert "".join(x["arm"] for x in group) == ("UKKU", "KUUK")[(s + j) % 2]


def fake():
    return {
        (s, r, str(n) * 4, b, m): [7, 10, 11, 5, 3, 20 + (s if b == "K" else 0) + m]
        for s in range(1, 7)
        for r in ("A", "L", "IT")
        for n in range(1, 9)
        for b in "UK"
        for m in (0, 1)
    }


def test_losses():
    from experiments.E025.post import score

    rows = fake()
    d = score(rows, "new", False)
    assert d["primary"] == "-28"
    assert d["arms"]["L"]["loo"] == [str(F(8 * (k - 21), 5)) for k in range(1, 7)]
    assert d["extra"] == ["0", "0"]
    assert d["arms"]["L"]["U"] == ["452"] * 6
    assert d["arms"]["L"]["ratio"] == "-7/113"
    assert d["arms"]["L"]["mirror"] == ["-28"] * 2
    assert not d["arms"]["L"]["sensitive"]
    assert d["arms"]["L"]["parts"]["K"][1] == 960


def test_outlier():
    from experiments.E025.post import score

    rows = fake()
    for key, p in rows.items():
        if key[3] == "U":
            p[-1] += 10
    assert score(rows, "sealed", False)["arms"]["L"]["sensitive"]
    rows[(6, "L", "8888", "K", 1)][4] += 100
    r = score(rows, "sealed", True)
    assert r["primary"] == str(F(52) - F(100, 12)) and r["conditional"]
    assert not r["arms"]["L"]["sensitive"]


@pytest.mark.parametrize("damage", ["missing", "extra", "bool", "negative", "unknown", "nan", "short"])
def test_bad_panel(damage):
    from experiments.E025.post import score

    rows = fake()
    k = next(iter(rows))
    if damage == "missing":
        del rows[k]
    elif damage == "extra":
        rows[(0, "A", "1111", "K", 0)] = rows[k]
    elif damage == "unknown":
        rows[(1, "A", "1111", "X", 0)] = rows.pop(k)
    elif damage == "short":
        rows[k].pop()
    else:
        rows[k][-1] = {"bool": True, "negative": -1, "nan": float("nan")}[damage]
    with pytest.raises(ValueError):
        score(rows, "new", False)


@pytest.mark.parametrize(
    "damage", ["read", "decision", "backward", "thread", "process", "wall", "float", None]
)
def test_nested(damage):
    from experiments.E025.post import parts

    r = dict(
        window=[10, 200, 200, 400, 400, 100],
        rounds=[
            dict(
                window=[20, 210, 210, 350, 350, 80],
                fwd=[30, 225, 225, 300, 300, 50],
                read=58,
                decision=64,
            )
        ],
    )
    a = r["rounds"][0]
    if damage == None:
        assert parts(r) == [10, 20, 8, 6, 16, 30]
        return
    if damage == "read":
        a["read"] = 49
    elif damage == "decision":
        a["decision"] = 81
    elif damage == "backward":
        r["rounds"].append(deepcopy(a))
    elif damage == "thread":
        a["fwd"][4] = 351
    elif damage == "process":
        a["window"][2] = 199
    elif damage == "float":
        a["read"] = 58.0
    else:
        a["window"][0] = 1
    with pytest.raises(ValueError):
        parts(r)
