from fractions import Fraction as Q
import pytest


def fixed():
    return {f"N0{i}": {"IT": 100, "L": 80 if i in (3, 6, 8) else 110} for i in range(1, 9)}


@pytest.mark.parametrize(
    "tag", ["good", "missing", "ties", "zero", "reverse", "double", "more", "negative", "float"]
)
def test_finite(tag):
    from experiments.E022.finite import enumerate_sets

    c = fixed()
    if tag == "missing":
        c.pop("N02")
    if tag == "ties":
        c = {k: {"IT": 99, "L": 99} for k in c}
    if tag == "zero":
        c = {k: {"IT": 0, "L": 0} for k in c}
    if tag == "reverse":
        c = dict(reversed(list(c.items())))
    if tag == "negative":
        c["N01"]["L"] = -1
    if tag == "float":
        c["N01"]["L"] = 0.0
    chosen = ["N03", "N06", "N08"]
    if tag == "double":
        chosen[0] = "N06"
    if tag == "more":
        chosen.append("N04")
    if tag not in ("good", "reverse", "ties", "zero"):
        with pytest.raises(ValueError):
            enumerate_sets(c, chosen)
        return
    v = enumerate_sets(c, chosen)
    if tag in ("zero", "ties"):
        assert len(v["best"]) == 56 and v["delta"] == 0 and v["rank"] == 1
        assert v["relative"] == (0 if tag == "ties" else None)
    else:
        assert [v[k] for k in ("I", "L", "H", "mean", "delta", "fixed")] == [
            800,
            790,
            740,
            Q(3185, 4),
            Q(225, 4),
            50,
        ]
        assert v["strata"][1]["mean"] == 30


@pytest.mark.parametrize(
    "s,d,k,J,ok",
    [
        (25, -5, -4, 20, False),
        (-25, 15, 1, -10, False),
        (0, 1, 1, 1, True),
        (10, 10, 5, 20, False),
        (0, 3, 0, 3, False),
        (0, 2, 1, 2, False),
    ],
)
def test_explain(s, d, k, J, ok):
    from experiments.E022.finite import mechanism

    v = mechanism(s, d, k, 0 if d == 2 else 1)
    assert v["J"] == J and v["support"] is ok


def test_fixed():
    from experiments.E022.finite import fixed

    assert fixed([(10, 30, 12), (30, 10, 12)]) == (8, -2)


def test_p():
    from experiments.E022.finite import predict

    p = predict()
    assert p["totals"] == {
        "I": [121, 136, 241274, 701811, 943085],
        "L": [134, 134, 267196, 692921, 960117],
        "H": [124, 133, 247256, 687904, 935160],
        "mean": [Q(1007, 8), Q(541, 4), Q(1003979, 4), Q(2793909, 4), 949472],
    }
    t = p["distribution"]
    assert [r["size"] for r in t["strata"]] == [1, 15, 30, 10] and t["delta"] == 14312
    assert [r["mean"] for r in t["strata"]] == [Q(114496 * i, 15) for i in range(4)]
    delta = [v[2] for v in t["sets"]]
    assert min(n for n in delta if n) == 3551 and max(delta) == 26900
    for i, g in zip([3, 6, 8], [-2717, -3651, -1557]):
        a = p["by_flow"][f"N0{i}"]["change"]
        assert a[:2] == [1, -1] and a[-1] == g
    a = p["by_flow"]["N05"]["change"]
    assert a[:2] == [2, 0] and a[-1] == 4254


def test_past():
    from experiments.E022.finite import past

    before, first, last, both = past()
    assert [z["rank"] for z in [before, first, last, both]] == [1, 4, 2, 2]
    assert before["delta"] == Q(552877921, 24) and both["delta"] == Q(5477086307, 192)
    assert both["best"] == [["N03", "N05", "N08"]]
    assert both["any_min"] == Q(34131708169, 24)
