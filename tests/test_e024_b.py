from copy import deepcopy
from fractions import Fraction
from functools import cache
from collections import Counter
from pathlib import Path
import pytest
from experiments.E023.integrity import digest, same


@cache
def plans(side):
    from experiments.E024 import schedule, schedule_ref

    return (schedule if side == 0 else schedule_ref).build()


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("case", "Q difference cost counts order balance meta total".split())
def test_design(side, case):
    from experiments.E024.schedule import report
    from experiments.E024 import schedule_ref

    seq = plans(side)
    allq = [p["blocks"][0]["tables"]["Q"] for p in seq]
    r = report(seq)
    if case == "Q":
        assert digest(allq) == "739bc2fd90fb6999512fd84c3a8892e0efe9fc37b7fa5ceafd3fcaba45c9697d"
    if case == "difference":
        assert r["diff"] == [22, 20, 24, 28, 30, 22]
    if case == "cost":
        assert [x["Q"][-1] for x in r["totals"]] == [
            10655575,
            10648100,
            10655841,
            10662705,
            10666196,
            10655745,
        ]
        assert Fraction(sum(x["Q"][-1] - x["T"][-1] for x in r["totals"]), 6) == Fraction(68371, 3)
    if case == "counts":
        for x in r["totals"]:
            assert [x[a] for a in "ILHCT"] == [
                [1277, 1553, 10676507],
                [1461, 1461, 10656551],
                [1369, 1507, 10623586],
                [1447, 1468, 10656105],
                [1429, 1477, 10634570],
            ]
            assert x["Q"][:2] == x["T"][:2]
    if case == "order":
        for s in seq:
            for b in s["blocks"]:
                assert len(b["order"]) == 276 and sum(map(len, b["cal"])) == 425
                for j in range(0, 276, 12):
                    assert [[f, a, 1 - m] for f, a, m in b["order"][j : j + 6]][::-1] == b["order"][
                        j + 6 : j + 12
                    ]
    if case == "balance":
        assert (
            r["cells"] == [3312, 2760]
            and sum(r["seams"].values()) == 552
            and sum(r["between"].values()) == 546
        )
    if case == "meta":
        schedule_ref.validate(seq)
    if case == "total":
        assert r["calls"] == [100944, 107316]


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("mut", "quota session offset swapped warm cal identity head mirror".split())
def test_tamper(side, mut):
    from experiments.E024 import schedule, schedule_ref

    x = deepcopy(plans(side))
    b = x[0]["blocks"][0]
    t = b["tables"]
    if mut == "quota":
        from experiments.E024.train_ref import train

        d = train()["rows"]
        i = next(k for k, v in t["Q"].items() if v == "IT")
        j = next(k for k, v in t["Q"].items() if v == "L" and d[i]["group"] != d[k]["group"])
        t["Q"][i], t["Q"][j] = "L", "IT"
    if mut == "session":
        t["Q"] = x[1]["blocks"][0]["tables"]["Q"]
    if mut == "offset":
        b["order"] = b["order"][6:] + b["order"][:6]
    if mut == "swapped":
        t["C"] = t["T"]
    if mut == "warm":
        x[2]["warm"].pop()
    if mut == "cal":
        b["cal"][0].reverse()
    if mut == "identity":
        b["order"][0][0] = "1111"
    if mut == "head":
        b["seed"] = 24010
    if mut == "mirror":
        b["order"][6] = b["order"][5]
    with pytest.raises(ValueError):
        (schedule_ref if not side else schedule).validate(x)


@pytest.mark.parametrize("f", ["8561", "8761", "8747", "8711"])
def test_engine_receipt(f):
    from experiments.E024.matrix import trial
    from experiments.E024.schedule_ref import inspect

    for a in "ILHCTQ":
        t = plans(0)[0]["blocks"][0]["tables"][a]
        x = trial(1, f, a, t)
        inspect(x, 1, f, a)
        x["lookup"]["lookups"] = 0
        with pytest.raises(ValueError):
            inspect(x, 1, f, a)
