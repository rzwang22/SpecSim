import pytest
from fractions import Fraction as Q


@pytest.mark.parametrize(
    "b,d,m,m3,wins",
    [
        (20001, Q(5767327, 2), Q(61177797, 2), Q(71087337, 2), 128),
        (20002, -10411021, 14180958, Q(46485291, 2), 64),
        (20003, Q(-52017123, 2), Q(17760501, 2), Q(33184335, 2), 0),
    ],
)
def test_past(b, d, m, m3, wins):
    from experiments.E021.past import history

    h = history()
    z = h["blocks"][b]
    assert [z[k] for k in ("delta", "gain", "gain3", "L_wins")] == [d, m, m3, wins]
    assert z["by_flow"]["N04"]["A_gain"] > 0
    assert sum(u["contribution"] for u in z["by_flow"].values()) == z["IT"] - z["M"]
    assert len(z["enumeration"]) == 256


def test_flip():
    from experiments.E021.past import history

    h = history()
    assert len(h["trials"]) == 3150
    flips = [t for t in h["trials"] if t[-1]]
    assert len(flips) == 1
    assert flips[0][:6] == [20001, "N08", "IT", 1, 12, "V"]
    assert flips[0][-5:-1] == [51857875, 7341958, 46090548, -19374295]
    assert h["blocks"][20001]["split08"] == [0, 128]


def test_loss():
    from experiments.E021.past import history

    h = history()
    assert h["mean"] == Q(-33535919, 3) and h["IT_loss"] == 0
    assert h["oracle"] == Q(5767327, 6)
    assert h["blocks"][20003]["by_flow"]["N06"]["loss"] == Q(372415, 2)
    assert h["N06A"] == [72, 6, 64, 1]


def test_prediction():
    from experiments.E021.mapping import freeze

    m = freeze()
    assert m["ticks"] == [989896, 960117, 943085, 935160, 928540]
    assert [f for f, v in m["two"].items() if v == "L"] == ["N03", "N06", "N08"]
    assert m["three"]["N04"] == "A"


@pytest.mark.parametrize("tag", ["repeat", "drop", "paid", "float", "unknown", "swap"])
def test_invalid(tag):
    from experiments.E021.mapping import parse
    from pathlib import Path

    l = Path("results/E020/forecast.tsv").read_text().splitlines()[:9]
    if tag == "repeat":
        l.append(l[1])
    if tag == "drop":
        l.pop()
    if tag == "paid":
        l[1] = l[1].replace("P", "R0")
    if tag == "float":
        l[1] += ".0"
    if tag == "unknown":
        l[1] = l[1].replace("N01", "N09")
    if tag == "swap":
        l[0] = l[0].replace("L\tIT", "IT\tL")
    with pytest.raises(ValueError):
        parse(l)
