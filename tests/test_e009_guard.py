import pytest

from specsim.admission import Snapshot, resolve
from specsim.admission_replay import replay
from specsim.online import simulate
from specsim.pricing import Prices
from test_e009_a import events, first, req


def long_stream(rule):
    rs = [req(str(i), 0, 3) for i in range(8)] + [req("late", 19, 1)]
    for r in rs:
        r.update(method="tree", drafts={"": [], "z": [], "zz": []}, scores={})
    return simulate(**dict(first(), requests=rs, admission=rule))


@pytest.mark.parametrize("prior,bound", [((0,1,0,2,0),4), ((1,1,0,0,0),2), ((0,0,0,0,0),1)])
def test_synthetic(prior,bound):
    s = Snapshot(0,9,0,len(prior),prior,False,Prices.from_costs(dict(D=2,X=0,Y=0,V=first()["v"])))
    _, _, guard = resolve("split_guard",9)
    result = guard(s,None)
    assert result.lower == bound and result.a >= bound


@pytest.mark.parametrize("rule,wait,total", [("split",38,62), ("split_guard",19,73)])
def test_delay(rule,wait,total):
    log = long_stream(rule)
    ds = events(log,"decision")
    assert sum("late" in d["deferred"] for d in ds) == wait//19
    assert events(log,"admit")[-1]["t_us"] == 19 + wait
    assert replay(log)["summary"][0]["drain_us"] == total
    if rule == "split_guard":
        assert ds[2]["lower"] == 1 and not ds[2]["offers"][0]["eligible"]
        ds[2]["lower"] = 0
        with pytest.raises(ValueError, match="lower"):
            replay(log)
