from dataclasses import replace
import pytest
from experiments.E014.bounds import inputs
from experiments.E013.work import CODES
from specsim.online import simulate


def system():
    from experiments.E014.fit import train
    from specsim.context import Contract, fixed

    v, proof = train()
    return Contract(v, v), fixed(), proof


def jobs():
    return [dict(r, prompt_tokens=len(CODES[r["id"]]["ids"])) for r in inputs("S01")]


def run(c, rule="tree_rate", arr=None, first=14000, transform=None):
    from copy import deepcopy

    batch = deepcopy(jobs())
    if transform:
        transform(batch)
    if arr:
        batch[2]["arrival_us"] = arr
    calls = []
    sd = rule != "ar"
    log = simulate(
        batch,
        m=2,
        mode="single" if sd else "ar_single",
        selector=rule if sd else None,
        v=dict(kind="fixed", us=5000),
        batch_budget=4 if sd else None,
        d=4902,
        admission="deadline",
        forest=True,
        deadlines={r["id"]: dict(first_budget_us=first, period_us=6000) for r in batch},
        registrations=calls,
        context=c,
    )
    return log, calls


@pytest.mark.parametrize("k", range(8))
def test_cell(k):
    v, _, p = system()
    m = 1 + k // 4
    h = [8, 16, 24, 25][k % 4]
    r = v.quote.bill((h,) * m, (1,) * m)
    assert r.ticks == [4864, 4989, 4864, 4864, 4711, 4977, 6137, 5095][k]
    assert r.fallback == (k in [0, 3, 7])
    assert p["denominator"] == "6972834" and p["ar_keys"] == 85


@pytest.mark.parametrize(
    "h,r",
    [
        ((), ()),
        ((False,), (1,)),
        ((1,), (True,)),
        ((1,), (0,)),
        ((-1,), (1,)),
        ((1,), ()),
        ((1.0,), (2,)),
    ],
)
def test_invalid(h, r):
    v, _, _ = system()
    with pytest.raises(ValueError):
        v.quote.bill(h, r)


def test_table():
    from experiments.E014.fit import build
    from fractions import Fraction

    for bad in ([], [(1, 3, False)], [(1, 0, 1)], [(1, 8, -1)], [(1, 8, 0)], [(True, 2, 1)]):
        with pytest.raises(ValueError):
            build(bad, 5000)
    v, _ = build([(1, 8, 2), (1, 8, 3)], 5000)
    assert v.bill((8,), (1,)).ticks == 3
    assert v.bill((4, 4), (1, 1)).source == "global"
    assert v.bill((8,), (1,)).ticks == 3
    with pytest.raises((AttributeError, TypeError)):
        v.cells = ()


def test_distribution():
    c, _, _ = system()
    a = c.quote.bill((5, 8), (3, 1))
    b = c.quote.bill((8, 5), (3, 1))
    assert (a.L, a.S, a.mS, a.pad, a.ticks, b.ticks) == (4, 8, 16, 1, 4711, 4977)
    assert c.quote.minimum == 4711 and c.quote.bill((5, 8), (3, 1)) == a
    log, calls = run(c, first=9700)
    sel = next(e for e in log if e["event"] == "select")["analysis"]
    assert sel["winner"]["r"] == [3, 1] and sel["g"] == 9613
    assert {x["M"] for x in sel["representatives"] if x["k"] == 2} == {0, 2}
    assert len(calls) == sum(e["event"] == "start" for e in log)
    assert sum(x["work_id"] == "1.A.V" for x in calls) == 1


@pytest.mark.parametrize("arr", [9612, 9613, 9614])
def test_arrival(arr):
    c, _, _ = system()
    log, _ = run(c, arr=arr)
    decision = next(e for e in log if e["event"] == "decision" and e["next_step"] == 2)
    assert decision["t_us"] == 9613 and ("S01C" in decision["queue"]) == (arr <= 9613)
    bills = [e["execution"] for e in log if e["event"] == "start" and e["stage"] == "V"]
    assert bills[0]["H"] == [5, 8] and bills[1]["H"] == [7, 9]


@pytest.mark.parametrize(
    "policy", ["ar", "root_only", "efficiency", "tree_rate", "tree_guard", "deadline_tree"]
)
def test_fixed(policy):
    from specsim.context import Contract

    c, f, _ = system()
    a, _ = run(Contract(f, f), policy)
    b, _ = run(None, policy)
    assert [[e["event"], e["t_us"], e.get("picks"), e.get("prefix")] for e in a] == [
        [e["event"], e["t_us"], e.get("picks"), e.get("prefix")] for e in b
    ]
    x, _ = run(Contract(f, c.charge), policy)
    assert next(e for e in x if e["event"] == "start" and e["stage"] == "V")["duration_us"] != 5000


def test_gap():
    c, _, _ = system()
    with pytest.raises(ValueError, match="score paths"):
        run(c, transform=lambda b: b[0]["drafts"].pop(""))
    log, calls = run(c, transform=lambda b: [b[0][k].pop("") for k in ("drafts", "scores")])
    assert log[-1]["covered"] is False and all(x["stage"] == "D" for x in calls)


@pytest.mark.parametrize("seed", range(35))
def test_offers(seed):
    from test_e011_b import small
    from specsim.context import fixed
    from specsim.forest import select, select_vectors
    from specsim.pricing import Prices
    from specsim.shape import Tariff

    v, _ = small(seed)
    v = replace(v, offers=v.offers[:2], members=v.members[:2])
    for name in ("deadline_tree", "tree_guard", "tree_rate", "root_only"):
        got, proof = select_vectors(name, v, fixed(), (7,) * len(v.offers))
        old, _ = select(name, v, Prices(2, 0, 0, Tariff("fixed", 5000)))
        assert got == old
        other = replace(v, offers=tuple(replace(o, options=o.options[::-1]) for o in v.offers))
        assert (got, proof) == select_vectors(
            name, other, fixed(), (7,) * len(v.offers), reverse_quotes=True
        )


def test_deadline_equality():
    from specsim.forest import select_vectors, Forest, MemberTime
    from specsim.policy import Node
    from specsim.budget import Offer, Option
    from specsim.context import fixed

    opt = lambda x, q: Option(Node(x, "R", x, x, None, "D", 1), q)
    o = Offer("R", 0, "", 3, 1, "D", 3, 0, 0, (opt("a", 1), opt("b", 1), opt("␃", 900)))
    v = Forest(2, (o,), 0, 2, (MemberTime("R", 0, 0, 5002, 5002, 0, True),))
    _, r = select_vectors("deadline_tree", v, fixed(), (1,))
    assert r["winner"]["W"] == 0 and r["winner"]["ids"] == [["R", "a"]]
    assert r["count"] == 3
    assert (
        select_vectors("tree_rate", replace(v, offers=(replace(o, remaining=1),)), fixed(), (1,))[0]
        == []
    )
