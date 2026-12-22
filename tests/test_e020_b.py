import pytest
from experiments.E019.probe import requests
from experiments.E018.event_check import inspect
from specsim.priced import execute
from specsim.context import fixed
from specsim.staged import Layers


def example(s=2, arr=None, limit=2, gap=None, arm="L"):
    a = requests(1 if arr is None else 2)
    r = a["requests"][0]
    r["limit"] = limit
    first = {(r["id"], ""): [(r["private_target"][0], 1000)]}
    if gap == "D1":
        first = {}
    if gap == "V":
        r["private_target"] = ""
    if arr is not None:
        q = a["requests"][1]
        q.update(arrival_us=arr, limit=1)
        first[q["id"], ""] = []
    a.update(rule=arm, curve=fixed(5), d_quote=3, d_exec=3, source=Layers(first, {}))
    return execute(**a, decision=s)


@pytest.mark.parametrize("s", [0, 1, 2, 3, 9])
@pytest.mark.parametrize("limit", [1, 2])
def test_serial(s, limit):
    raw = example(s, limit=limit)
    r = inspect(raw, {})
    assert r["ticks"] == 8 + s and r["people"]["S01A"]["delivery"] == [8 + s] * limit
    assert [e["stage"] for e in raw["registrations"]] == ["D1"] + ["S"] * bool(s) + ["V"]
    assert [e["t_us"] for e in raw["events"] if e["event"] == "start"][-1] == 3 + s
    assert [e["t_us"] for e in raw["events"] if e["event"] == "decision"] == [3]


@pytest.mark.parametrize("t", [3, 4, 5, 10])
def test_frozen(t):
    r = inspect(example(arr=t), {})
    assert r["people"]["S01A"]["delivery"] == [10, 10]
    assert r["people"]["S01B"]["delivery"] == [20]


@pytest.mark.parametrize("gap,t", [("V", 10), ("D1", 3)])
def test_gap(gap, t):
    assert inspect(example(gap=gap), {})["ticks"] == t


def test_ar():
    raw = example(arm="A")
    assert inspect(raw, {})["ticks"] == 10
    assert not any(e["event"] == "decision" for e in raw["events"])


@pytest.mark.parametrize("x", [-1, True, 1.5, {}, {"X": 1}])
def test_charge(x):
    with pytest.raises(ValueError):
        example(x)


@pytest.mark.parametrize(
    "tag", ["early", "overrun", "cancel", "omit", "duplicate", "snapshot", "orphan", "ledger", "free"]
)
def test_corrupt(tag):
    raw = example(0 if tag == "free" else 2)
    events = raw["events"]

    def get(k, s=None):
        return next(e for e in events if e["event"] == k and (not s or e["stage"] == s))

    if tag == "early":
        get("start", "V")["t_us"] -= 1
    if tag == "overrun":
        get("start", "S")["duration_us"] += 1
    if tag == "cancel":
        get("complete", "S")["event"] = "cancel"
    if tag == "omit":
        events.remove(get("create", "S"))
    if tag == "duplicate":
        events.insert(events.index(get("release", "S")), get("release", "S"))
    if tag == "snapshot":
        get("start", "S")["frozen"] = []
    if tag == "orphan":
        events.remove(get("decision"))
    if tag == "ledger":
        raw["registrations"].pop()
    if tag == "free":
        get("decision")["cost"] = 1
    with pytest.raises(ValueError):
        inspect(raw, {})


def test_cases():
    from experiments.E020.matrix import domain

    cases = list(domain())
    assert len(set(cases)) == len(cases) == 1912
