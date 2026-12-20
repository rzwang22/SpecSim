"""A. Terminal clipping cannot spend freed slots or skip a physical draft."""
from dataclasses import asdict, FrozenInstanceError

import pytest

from specsim.batches import simulate
from specsim.shape_tables import tables


def fifo(target="a"):
    return [
        dict(id="R", limit=1, private_target=target, method="tree",
             drafts={"": ["a"]}, scores={"": [["a", 1000]]}),
        dict(id="S", limit=3, private_target="uvw", method="tree", depth=2,
             drafts={"": ["uv", "u"], "uv": ["uvw"]},
             scores={"": [["uv", 800], ["u", 900]], "uv": [["uvw", 700]]}),
        dict(id="T", limit=1, private_target="t", method="tree",
             drafts={"": ["t"]}, scores={"": [["t", 900]]}),
    ]


def project(events, kind, *fields):
    return [tuple(e[k] for k in fields) for e in events if e["event"] == kind]


@pytest.mark.parametrize("kind,total,cropped", [
    ("exact", 26, 20), ("fixed", 18, 18), ("bucket", 26, 22),
])
@pytest.mark.parametrize("target", ["a", "z", "␃"])
def test_trim_only_then_fifo(kind, total, cropped, target):
    kw = dict(m=2, batch_budget=4, x=1, y=1, v=dict(kind=kind))
    full, cut = [simulate(fifo(target), selector=p, **kw) for p in ("global", "trim")]
    for kind, fields in [
        ("admit", ("step", "slot", "request_id")),
        ("commit", ("step", "request_id", "tokens", "prefix")),
        ("target_read", ("step", "request_id", "offset", "token")),
        ("stop", ("step", "request_id", "reason")),
        ("draft_read", ("step", "request_id", "snapshot", "nodes")),
    ]:
        assert project(full, kind, *fields) == project(cut, kind, *fields)
    rows = tables(cut)
    assert (full[-1]["t_us"], cut[-1]["t_us"]) == (total, cropped)
    assert [s["L"] for s in rows["steps"]] == [3, 2]
    assert [s["idle"] for s in rows["steps"]] == [1, 2]
    assert rows["summary"][0]["D_calls"] == rows["summary"][0]["V_calls"] == 2
    assert rows["summary"][0]["accepted"] == 1
    a, b = [e["analysis"] for e in cut if e["event"] == "select"]
    assert a["order"] == [["R", "a"], ["S", "u"]] and a["clipped"] == [["R", "a"]]
    assert b["clipped"] == [["T", "t"], ["S", "uvw"]]
    assert (a["chosen"], b["chosen"]) == (1, 0)
    if kw["v"]["kind"] == "exact":
        assert [(q["k"], q["L"], q["step_us"]) for q in a["quotes"]] == [(0, 2, 9), (1, 3, 11)]
    if kw["v"]["kind"] == "bucket":
        assert rows["steps"][0]["P"] == tables(full)["steps"][0]["P"] == 4
        assert rows["steps"][0]["H"] == 1


def test_quote_boundary_and_public_inputs(monkeypatch):
    from specsim import policies
    from specsim.pricing import Priced

    observed = []

    def inspect(view, prices):
        assert set(asdict(view)) == {"budget", "offers"}
        assert set(asdict(prices)) == {"d", "x", "y", "rate"}
        assert prices.rate.buckets == (1, 2, 4)
        assert [o.request_id for o in view.offers] == ["R", "S"]
        with pytest.raises(FrozenInstanceError):
            prices.rate.base = 999
        for _ in range(30):
            assert prices.quote((2, 3)).duration_us == 14
        assert prices.quote((2, 2)).duration_us == 9
        observed.append(view)
        return (), {}

    monkeypatch.setitem(policies.POLICIES, "inspect", Priced(inspect))
    order = []
    events = simulate([fifo()[0], dict(fifo()[0], id="S")], m=2, batch_budget=2,
                      selector="inspect", registrations=order, v=dict(kind="bucket", buckets=[1, 2, 4]),
                      case_id="opaque")
    assert len(observed) == 1
    assert [e["stage"] for e in order] == ["D", "V"] and events[-1]["t_us"] == 7


def test_immutable_cost_alias(monkeypatch):
    from specsim import policies
    from specsim.pricing import Priced

    def change(view, prices):
        object.__setattr__(prices.rate, "per_row", 0)
        return (), {}

    monkeypatch.setitem(policies.POLICIES, "mutate", Priced(change))
    order = []
    with pytest.raises(ValueError, match="modified"):
        simulate(fifo(), m=2, batch_budget=4, selector="mutate", x=1, registrations=order,
                 v=dict(kind="exact"))
    assert [e["stage"] for e in order] == ["D"]


def test_eos_not_at_public_end_and_original_integer_v():
    from specsim.batch_stats import replay
    events = simulate([dict(id="R", limit=3, private_target="␃", drafts={"": "␃"},
                            scores={"": [["␃", 750]]})], selector="trim", batch_budget=2)
    assert replay(events)[-1]["accepted"] == 1
    assert events[-1]["t_us"] == 7


def test_roots_infeasible_before_charging():
    order = []
    with pytest.raises(ValueError, match="infeasible"):
        simulate(fifo(), m=2, selector="trim", batch_budget=1, registrations=order)
    assert not order
