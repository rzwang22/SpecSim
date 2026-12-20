from dataclasses import asdict, replace
from random import Random
import pytest
from experiments.E011.subsets import enumerate_forest
from specsim.forest import MemberTime, Forest, select
from specsim.budget import Offer, Option, freeze
from specsim.policy import Node
from specsim.pricing import Prices
from specsim.shape import Tariff
from specsim.online import simulate
from test_e011_a import case, events


def small(seed):
    rnd = Random(18191 + seed)
    offers = []
    people = []
    for i in range(rnd.randint(1, 3)):
        r = f"r{8 - i}"
        root = "z" * rnd.randrange(3)
        weight = rnd.choice([0, 100, 400, 500])
        scores = {"b": 500, "a": weight, "ac": weight // 2, "ad": weight // 2, "␃": 0}
        if seed % 8 == 0:
            scores = {"a": 500, "␃": 500}
        if seed % 17 == 0:
            scores = {}
        order = list(scores)
        rnd.shuffle(order)
        nodes = tuple(
            Option(
                Node(root + p, r, root + p, p[-1], root + p[:-1] if len(p) > 1 else None, "D", 1),
                scores[p],
            )
            for p in order
        )
        offers.append(Offer(r, i, root, rnd.randint(1, 4), 1, "D", rnd.randint(1, 5), 0, 0, nodes))
        people.append(
            MemberTime(
                r,
                i,
                0,
                rnd.choice([1, 10, 17, 21, 50]),
                rnd.randint(1, 6),
                len(root),
                rnd.choice([True, True, False]),
            )
        )
    prices = Prices(2, seed % 3, seed % 4, Tariff("bucket", 1, 2, (1, 2, 4), 3))
    return Forest(len(offers) + rnd.randrange(7), tuple(offers), 7, 9, tuple(people)), prices


@pytest.mark.parametrize("seed", range(240))
def test_every_size(seed):
    v, p = small(seed)
    items = [
        (asdict(m), o.root, o.remaining, o.cap, {i.node.path: i.score for i in o.options})
        for m, o in zip(v.members, v.offers)
    ]
    for name in ("tree_rate", "tree_guard", "deadline_tree"):
        wanted = enumerate_forest(name, items, v.budget, 7, p.d, p.x, p.y, p.rate.record())
        picks, log = select(name, v, p)
        assert log == wanted
        row = log["choices"][log["chosen"]]
        assert row["ids"] == [[q.option.node.request_id, q.option.node.path] for q in picks]
        assert freeze(v, picks)["rows"] == row["L"]
        inv = replace(v, offers=tuple(replace(o, options=o.options[::-1]) for o in v.offers))
        assert select(name, inv, p) == (picks, log)


@pytest.mark.parametrize("policy,k", [("tree_rate", 1), ("tree_guard", 0), ("deadline_tree", 0)])
def test_guard(policy, k):
    jobs = []
    log = simulate(
        **case(
            selector=policy,
            deadlines={"A": {"first_budget_us": 5, "period_us": 7}},
            x=0,
            y=0,
            v={"kind": "bucket"},
        ),
        registrations=jobs,
    )
    assert events(log, "select")[0]["analysis"]["chosen"] == k
    assert len(events(log, "select")) == len([j for j in jobs if j["stage"] == "V"])


def test_room_and_wide():
    for i in range(40):
        v, p = small(i)
        v = replace(v, members=tuple(replace(m, F=10000, h=True) for m in v.members))
        ans = [select(k, v, p) for k in ("tree_rate", "tree_guard", "deadline_tree")]
        assert ans[0] == ans[1] == ans[2]


def test_only_root_control():
    v, p = small(20)
    assert select("root_only", v, p)[0] == []
