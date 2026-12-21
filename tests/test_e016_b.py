import pytest
from test_e016_a import setup_case, go, find
from specsim.context import fixed


@pytest.mark.parametrize("t,total", [("abc", 9891), ("axc", 16874)])
def test_upper(t, total):
    log = go(setup_case(t, "U"))
    e = find(log, "extension")[0]
    assert e["upper"] == [2800, 9891] and e["action"]
    w = e["shallow"]
    assert (w["N"], w["T"]) == (1900, 6858)
    assert 2800 * w["T"] - w["N"] * 9891 == 409500
    assert 2700 * w["T"] - w["N"] * 9891 == -276300
    assert find(log, "select")[0]["rho2"] == [2700, 9891]
    assert log[-1]["t_us"] == total


@pytest.mark.parametrize("b", [999, 1000, 1001])
def test_strict(b):
    a = setup_case(rule="U")
    a["source"].first["p", ""] = [("a", 1000)]
    if b >= 1000:
        a["source"].second = None
    log = go(a, curve=fixed(1000), fees=dict(a=1000, b=b))
    assert len(find(log, "create", "D2")) == int(b < 1000)
    assert find(log, "extension")[0]["upper"] == [3000, 2000 + b]


def test_child():
    a = setup_case()
    a["source"].second["p", "", "a"] = [("␃", 900)]
    assert not any(e["path"].endswith("␃") for e in find(go(a), "accept"))
    a["source"].second["p", "", "a"] = [("b", 901)]
    with pytest.raises(ValueError):
        go(a)


@pytest.mark.parametrize("p,a", [(4902, 1994), (4000, 1627), (3000, 1220), (2000, 814)])
def test_price(p, a):
    from experiments.E016.fit import fit, scalar

    v, d, proof = fit()
    assert proof["base"] == [6836584, 2781000, 4026625, 17875]
    assert proof["V"]["denominator"] == "6972834"
    assert scalar(p) == dict(a=a, b=p - a)
    assert [x for x, s in v.cells] == [4864, 4989, 4864, 4864, 4711, 4977, 6137, 5095]


def test_nonmonotone():
    a = setup_case()
    a["requests"][0].update(prompt_tokens=24)
    a["requests"].append(dict(a["requests"][0], id="q", prompt_tokens=23))
    for p in ("", "a", "ab"):
        a["source"].first["q", p] = []
    a["source"].first["p", ""] = [("a", 1)]
    a["source"].first["q", ""] = [("a", 120)]
    w = find(go(a, rule="L"), "select")[0]["winner"]
    assert w["V"] == 5095 and w["ids"] == [["p", "a"], ["q", "a"]]


@pytest.mark.parametrize(
    "field,value",
    [
        ("step", 2),
        ("stage", "bad"),
        ("roots", ["a"]),
        ("members", ["q"]),
        ("action", 1),
        ("case", "bad"),
        ("step", True),
    ],
)
def test_deny(field, value):
    a = setup_case()
    grant = dict(step=1, case="example", stage="extend", roots=[""], members=["p"], action=False)
    assert len(find(go(a, plan=[grant]), "receipt")) == 1
    with pytest.raises(ValueError):
        go(a, plan=[grant | {field: value}])
    with pytest.raises(ValueError):
        go(a, plan=[grant, grant])
    with pytest.raises(ValueError):
        go(a, plan=[])


def test_witness():
    from experiments.E016.bounds import certificate, witness

    for domain in ("AL", "ALF"):
        c = certificate("S01", domain)
        raw = witness(c)
        assert raw["events"][-1]["t_us"] == c["ticks"]
        assert len(raw["plan"]) == len(find(raw["events"], "receipt"))
