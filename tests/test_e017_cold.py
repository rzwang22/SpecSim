import pytest
from test_e017_a import sample, add, act, go, find


@pytest.mark.parametrize("rule,expected", [("C", "AAL"), ("CT", "AAA")])
def test_new(rule, expected):
    a = add(sample(rule), 1)
    e = go(a)
    assert act(e) == expected
    assert find(e, "begin")[1]["triggers"] == dict(I=False, C=True, T=False)
    assert e == go(a, reverse=True)


@pytest.mark.parametrize("rule", ["C", "CT"])
def test_waiting(rule):
    a = sample(rule)
    a["requests"].append(dict(a["requests"][0], id="z"))
    for p in ("", "a", "ab"):
        a["source"].first["z", p] = []
    e = go(add(a, 1))
    assert find(e, "begin")[1]["action"] == "L"
    assert act(e) == ("ALLA" if rule == "C" else "ALAA")
    assert find(e, "begin")[-1]["triggers"] == dict(I=False, C=True, T=True)
    assert len(find(e, "create", "V")) == 4
