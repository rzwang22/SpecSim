from copy import deepcopy
from fractions import Fraction as F
from functools import cache
import pytest
from experiments.E023.integrity import same, digest


@cache
def model(side):
    from experiments.E024 import fit, train_ref

    return (fit if side == "cpu" else train_ref).train()


@pytest.mark.parametrize("side", ["cpu", "ref"])
@pytest.mark.parametrize(
    "field", ["grid", "groups", "split", "T", "C", "H", "boundary", "names", "reverse", "raw"]
)
def test_fit(side, field):
    x = model(side)
    arms = x["tables"]
    d = x["rows"]
    if field == "grid":
        assert len(x["grid"]) == 35 and x["best"] == [590] and x["theta"] == 590
        assert x["gain"]["T"] == "640059217/16"
        assert x["ablations"] == [550, 1444]
    if field == "groups":
        assert [[g["n"], g["C"], g["H"], g["T"]] for g in x["groups"].values()] == [
            [18, "L", 5, 1],
            [67, "L", 37, 12],
            [7, "IT", 4, 3],
        ]
    if field == "split":
        for a, n in zip("LHC", [16, 30, 17]):
            assert sum(arms["T"][f] != arms[a][f] for f in d) == n
        assert sum(arms["T"][f] == "IT" and arms["C"][f] == "L" for f in d) == 13
    if field in ("H", "C", "T"):
        assert (
            digest(arms[field])
            == dict(
                T="d6687decacbe4f1029f0a7c00dc20691a98d95dd0597ff305f2ca1fa83bca315",
                C="cbb4f1c3b1149f85b5b1fab38ce9e043d10aad683854e09bc24832226b2ac793",
                H="68f3a0e7796ae3bb7ee09871ec73655599afd6f5af2bd419412515d1c072e4d9",
            )[field]
        )
    if field == "boundary":
        for f in ["8712", "8747", "8784", "7224", "7724", "8711"]:
            assert (d[f]["p"], arms["T"][f]) == (
                (590, "L") if f in ["8712", "8747", "8784"] else (703, "IT")
            )
    if field == "names":
        assert (
            sorted(f for f, v in arms["T"].items() if v == "IT")
            == "7224 7261 7265 7268 7416 7488 7724 7761 7765 7768 8711 8744 8761 8765 8768 8778".split()
        )
    if field == "reverse":
        assert (
            F(x["gain"]["H"]) < F(x["gain"]["T"])
            and sum(d[f]["p"] for f in d if arms["H"][f] != arms["T"][f]) == 10984
        )
    if field == "raw":
        assert len(d) == 92
        for v in d.values():
            i, l, h, r = map(F, v["w"])
            assert 2 * F(v["d"]) == l - i + (r - h if v["p"] > 0 else h - r)


@pytest.mark.parametrize("target", ["grid", "theta", "d", "arm", "group", "extreme"])
@pytest.mark.parametrize("side", ["cpu", "ref"])
def test_dual(target, side):
    from experiments.E024 import fit, train_ref

    x = deepcopy(model(side))
    if target == "grid":
        x["grid"].pop()
    if target == "theta":
        x["theta"] = 550
    if target == "d":
        x["rows"]["8712"]["d"] = str(-F(x["rows"]["8712"]["d"]))
    if target == "arm":
        x["tables"]["T"]["8747"] = "IT"
    if target == "group":
        x["tables"]["C"]["8747"] = "IT" if x["tables"]["C"]["8747"] == "L" else "L"
    if target == "extreme":
        x["range"][1] += 1
    with pytest.raises(ValueError):
        (train_ref if side == "cpu" else fit).validate(x)


def test_no_magic():
    from experiments.E024.fit import search, calibrate

    assert search([1, 2], [0, 0])[1] == [0, 1, 2]
    assert search([-2, 0], [3, 4])[1] == [-3]
    x = model("cpu")
    rows = {f: [F(t) for t in v["w"]] for f, v in x["rows"].items()}
    for f, v in x["rows"].items():
        if v["p"] == 590:
            rows[f][1] += 100_000_000
    assert calibrate(rows, x["range"])["theta"] < 590
    same(x, model("ref"), "two reconstructions")
