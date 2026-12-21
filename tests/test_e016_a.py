import pytest
from experiments.E015.inputs import rate
from experiments.E012.codec import pack, unpack


def setup_case(target="abc", rule="F"):
    from specsim.staged import Layers

    item = dict(
        id="p",
        limit=3,
        arrival_us=0,
        private_target=target,
        prompt_tokens=7,
        method="tree",
        capacity=4,
        depth=2,
        budget=3,
    )
    source = Layers(
        {("p", ""): [("a", 900)], ("p", "a"): [], ("p", target[:2]): []}, {("p", "", "a"): [("b", 800)]}
    )
    return dict(requests=[item], source=source, curve=rate(), fees=dict(a=1994, b=2908), rule=rule)


def go(args, **kwargs):
    from specsim.staged import execute

    return execute(**(args | kwargs))["events"]


def find(log, k, stage=None):
    return [e for e in log if e["event"] == k and (not stage or e["stage"] == stage)]


@pytest.mark.parametrize("t", ["abc", "axc"])
@pytest.mark.parametrize("rule", list("ALF"))
def test_hand(rule, t):
    args = setup_case(t, rule)
    source = args["source"]
    read = source.read
    times = []

    def spy(stage, i, root, parent, t):
        assert rule != "A" and (stage != "D2" or rule == "F")
        times.append((stage, t))
        return read(stage, i, root, parent, t)

    source.read = spy
    log = go(args)
    assert times == [(e["stage"], e["t_us"]) for e in find(log, "release") if e["stage"] != "V"]
    assert log[-1]["t_us"] == dict(A=14717, L=13841, F=9891 if t == "abc" else 16874)[rule]
    assert log == go(args, reverse=True)
    if rule == "F":
        assert [x["producer"] for x in find(log, "pending")] == ["1.A.D1", "1.A.D2"]
        assert find(log, "start", "V")[0]["sources"] == [["1.A.D1", "1.A.D2"]]
        assert (
            find(log, "published", "D1")[0]["seq"]
            < find(log, "extension")[0]["seq"]
            < find(log, "create", "D2")[0]["seq"]
        )
        assert [e["t_us"] for e in find(log, "release")][:3] == [1994, 4902, 9891]


def test_trace():
    from experiments.E016.inputs import dataset

    data, s = dataset()
    assert (
        len(s.first),
        len(s.second),
        sum(map(len, s.first.values())) + sum(map(len, s.second.values())),
    ) == (384, 703, 1471)
    r = data["S03"][0]
    root = r["private_target"][:10]
    assert sorted(unpack(t)[0] for t, q in s.first["S03A", root]) == [0, 187]
    assert unpack(s.second["S03A", root, root + pack([187])][0][0]) == [510]
    for n in (10, 11):
        root = r["private_target"][:n]
        a = setup_case()
        a["requests"] = [
            dict(
                r,
                limit=12 - n,
                private_target=r["private_target"][n:],
                prompt_tokens=r["prompt_tokens"] + n,
            )
        ]
        a["source"].first.update(
            {
                (r["id"], p[n:]): v
                for (i, p), v in s.first.items()
                if i == r["id"] and p.startswith(root)
            }
        )
        a["source"].second.update(
            {
                (r["id"], p[n:], j[n:]): v
                for (i, p, j), v in s.second.items()
                if i == r["id"] and p.startswith(root)
            }
        )
        log = go(a)
        assert len(find(log, "read", "D2")) == 11 - n
        assert all(len(p) < 2 for p in find(log, "start", "V")[0]["inputs"][0]["paths"])


@pytest.mark.parametrize("tick", [0, 1994, 4902, 9891, 9900])
def test_collision(tick):
    a = setup_case()
    a["requests"] += [dict(a["requests"][0], id="q", arrival_us=tick, limit=1)]
    a["source"].first["q", ""] = []
    log = go(a)
    assert find(log, "arrival")[1]["t_us"] == tick
    assert len(find(log, "start", "V")[0]["members"]) == (1 if tick else 2)
    assert len(find(log, "start", "D2")[0]["queries"]) == 1
    assert log == go(a, reverse=True)


@pytest.mark.parametrize("level", [1, 2])
def test_gap(level):
    a = setup_case()
    a["source"].second.clear()
    if level == 1:
        a["source"].first.clear()
    else:
        assert go(a, rule="L")[-1]["covered"]
    log = go(a)
    assert not log[-1]["covered"] and log[-1]["t_us"] == [1994, 4902][level - 1]
    assert not find(log, "create", "V") and not find(log, "pending", "D2")
    assert len(find(log, "retire")) == level - 1


def test_partial_block():
    a = setup_case()
    a["source"].first["p", ""].append(("x", 0))
    log = go(a)
    assert len(find(log, "read", "D2")) == 2 and not find(log, "pending", "D2")
    assert find(log, "gap")[0]["offset"] == 1


@pytest.mark.parametrize("nodes", [[], [("␃", 100)], [("a", 0)]])
def test_empty(nodes):
    a = setup_case()
    a["source"].first["p", ""] = nodes
    a["source"].second["p", "", "a"] = [("b", 0)]
    log = go(a)
    assert len(find(log, "create", "D2")) == int(nodes == [("a", 0)])
    assert not find(log, "accept")
    assert log[-1]["covered"]


@pytest.mark.parametrize("target", ["", "a", "ab", "␃"])
def test_partial(target):
    a = setup_case()
    a["requests"][0]["private_target"] = target
    log = go(a)
    assert log[-1]["covered"] == (target == "␃")
    assert len(find(log, "accept")) == (len(target) if target != "␃" else 0)


def test_none():
    a = setup_case()
    a["requests"][0].update(limit=0, arrival_us=64)
    assert go(a)[-1]["t_us"] == 64
    assert go(a, requests=[])[-1]["t_us"] == 0
    assert not find(go(a), "create")
