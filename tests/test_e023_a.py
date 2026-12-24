import pytest
from copy import deepcopy
from hashlib import sha256


@pytest.mark.parametrize(
    "code,d,v,l,w,i_cost,l_cost",
    [
        ("8561", 14, 17, 16, 16, 116786, 115797),
        ("8761", 14, 17, 16, 16, 116786, 118383),
        ("8526", 13, 16, 15, 15, 109662, 106506),
        ("7488", 14, 17, 16, 16, 116786, 119656),
    ],
)
def test_hand(code, d, v, l, w, i_cost, l_cost):
    from experiments.E023.population import run
    from experiments.E023.reference import verify

    for rule, a, b, t in [("IT", d, v, i_cost), ("L", l, w, l_cost)]:
        raw, r = run(code, rule, code + "-" + rule)
        assert (r["d"], r["v"], r["t"]) == (a, b, t)
        verify(raw, r, code, rule, code + "-" + rule)


@pytest.mark.parametrize("f", ["0000", "1239", "123", "N01", 1111, "11a1", "１１１１"])
def test_code(f):
    from experiments.E023.population import mapping

    with pytest.raises(ValueError):
        mapping(f)


def test_shape():
    from experiments.E023.population import run, fees

    assert fees() == [4864, 4989, 4864, 4864, 4711, 4977, 6137, 5095]
    for a in ("IT", "L"):
        one, two = [run(f, a, "contender")[1]["rounds"] for f in ("8561", "8761")]
        assert one[0]["key"] != two[0]["key"]
        diff = {
            i: y["ticks"] - x["ticks"]
            for i, (x, y) in enumerate(zip(one, two, strict=True), 1)
            if x["ticks"] != y["ticks"]
        }
        assert diff == ({1: 266, 6: 1160, 8: 1160} if a == "L" else {})


@pytest.mark.parametrize("bad", ["reg", "candidate", "charge", "key", "commit", "source", "summary"])
def test_counterfeit(bad):
    from experiments.E023.population import run
    from experiments.E023.reference import verify

    raw, x = run("8561", "L", "key")
    if bad == "reg":
        raw["registrations"][0]["t_us"] += 1
    elif bad == "summary":
        x["t"] += 1
    else:
        event = {
            "commit": "commit",
            "source": "start",
            "key": "start",
            "charge": "start",
            "candidate": "select",
        }[bad]
        e = next(t for t in raw["events"] if t["event"] == event)
        if bad == "source":
            e["bindings"][1][1] = "N07B"
        if bad == "key":
            e["physical_key"] = "0" * 64
        if bad == "charge":
            e["charged"] += 1
        if bad == "candidate":
            e["winner"]["ids"].reverse()
        if bad == "commit":
            e["tokens"] = []
    with pytest.raises((ValueError, AssertionError)):
        verify(raw, x, "8561", "L", "key")


def test_alias():
    from experiments.E023.population import mapping, config

    assert list(mapping("8561").items()) == [
        ("8561A", "N08A"),
        ("8561B", "N05B"),
        ("8561C", "N06C"),
        ("8561D", "N01D"),
    ]
    x = config("1111", "L", "repeat")
    assert [r["id"] for r in x["requests"]] == ["1111" + a for a in "ABCD"]
    assert [r["source_id"] for r in x["requests"]] == ["N01" + a for a in "ABCD"]


def test_rules():
    from experiments.E023.population import delta

    assert delta({"d": 10, "v": 12, "t": 42}, {"d": 12, "v": 11, "t": 42}) == [2, -1, 0, "L", "L", "L"]


def test_full():
    from experiments.E023.population import codes

    x = list(codes())
    assert len(x) == len(set(x)) == 4096 and x == sorted(x) and x[0] == "1111" and x[-1] == "8888"
