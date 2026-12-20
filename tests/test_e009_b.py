from copy import deepcopy
import pytest

from specsim.online import simulate
from test_e009_a import events, first, req


def test_control():
    assert simulate(**first(), admission="fill")[-1]["t_us"] == 46


@pytest.mark.parametrize("bucket,a,t", [([8, 16], 6, 35), ([8, 9, 16], 7, 32), ([8], 7, 35)])
def test_shape(bucket, a, t):
    p = first()
    p["v"]["buckets"] = [1, 2, 4]+bucket
    log = simulate(**p, admission="split")
    d = events(log, "decision")[1]
    assert d["a"] == a and log[-1]["t_us"] == t
    assert [o["J"] for o in d["offers"]] == [26,30,30,30,30,26,24,{2:35,3:21,1:24}[len(bucket)]]
    from specsim.admission_replay import replay
    assert replay(log)["summary"][0]["drain_us"] == t


def test_cap_total():
    log = simulate(**first(), admission={"cap": 3})
    assert events(log, "decision")[1]["a"] == 1
    assert all(len(e["members"]) <= 3 for e in events(log, "start"))
    from specsim.admission_replay import replay
    replay(log)


def test_cap_alias():
    assert simulate(**first(), admission={"cap": 9}) == simulate(**first(), admission="fill")


@pytest.mark.parametrize("v", [dict(kind="fixed", us=2), dict(kind="exact", a=0, b=3)])
def test_linear(v):
    assert [d["a"] for d in events(simulate(**dict(first(), v=v), admission="split"), "decision")] == [2,7]


def test_ar_and_price_purity(monkeypatch):
    import specsim.admission as m
    args = dict(requests=[req(str(i), 0, 1) for i in range(9)], mode="ar_single", m=9,
                v=first()["v"], admission="split", d=13, x=21, y=8)
    jobs = []
    log = simulate(**args, registrations=jobs)
    assert [e["a"] for e in events(log, "decision")] == [8, 1]
    assert log[-1]["t_us"] == 20
    original = m.offers

    def backwards(s, lower):
        result = original(s, lower)
        assert result == original(s, lower)
        return tuple(reversed(result))

    monkeypatch.setattr(m, "offers", backwards)
    actual = []
    assert simulate(**args, registrations=actual) == log
    assert jobs == actual and len(jobs) == 2


@pytest.mark.parametrize("change", ["a", "prior", "J", "rule", "remove", "repeat"])
def test_reject(change):
    from specsim.admission_replay import replay
    log = simulate(**first(), admission="split")
    d = events(log, "decision")[1]
    if change == "remove":
        log.remove(d)
    elif change == "repeat":
        log.insert(d["seq"], deepcopy(d))
    elif change == "rule":
        d["rule"] = "fill"
    elif change == "prior":
        d["prior"][0] = True
    elif change == "J":
        d["offers"][0]["J"] += 1
    else:
        d["a"] = True
    for i, row in enumerate(log, 1):
        row["seq"] = i
    with pytest.raises(ValueError, match="seq"):
        replay(log)
