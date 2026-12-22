import pytest
from itertools import combinations, permutations
from collections import Counter
from copy import deepcopy
from experiments.E022.format import N, ARMS


def test_orbits():
    from experiments.E022.schedule import orbits

    r = orbits()
    assert len(r) == 7 and ["".join(map(str, t)) for t in r] == [
        "012",
        "013",
        "014",
        "015",
        "016",
        "024",
        "025",
    ]


def test_balance():
    from experiments.E022.schedule import schedule

    seq = schedule()
    assert len(seq) == 7
    triples = []
    for s in seq:
        positions = Counter()
        near = Counter()
        match = Counter()
        assert len(s["blocks"]) == 8
        for b in s["blocks"]:
            q = b["tables"]["Q"]
            triples.append(tuple(f for f in N if q[f] == "L"))
            assert len(b["order"]) == 64 and len(set(b["shifts"])) == 4
            for f in N:
                match[q[f] == b["tables"]["H"][f]] += 1
                arms = [a for x, a, j in b["order"] if x == f]
                assert arms[:4] == arms[4:][::-1]
                for line in [arms[:4], arms[4:]]:
                    positions.update((f, a, j) for j, a in enumerate(line))
                    near.update((f, a, v) for a, v in zip(line, line[1:]))
        assert match == {True: 34, False: 30}
        assert len(near) == 96 and set(near.values()) == {4}
        assert len(positions) == 128 and set(positions.values()) == {4}
    assert sorted(triples) == list(combinations(N, 3))
    assert set(Counter(pair for t in triples for pair in combinations(t, 2)).values()) == {6}


@pytest.mark.parametrize("bad", "ok dup perm group shuffle cal swap shift quota name extra".split())
def test_plan(bad):
    from experiments.E022.schedule import schedule
    from experiments.E022.independent import assignment

    plan = deepcopy(schedule())
    first = plan[0]["blocks"]
    p = first[0]
    if bad == "dup":
        first[1] = first[0]
    if bad == "perm":
        p["order"][0], p["order"][1] = p["order"][1], p["order"][0]
    if bad == "group":
        first[0], plan[1]["blocks"][0] = plan[1]["blocks"][0], p
    if bad == "shuffle":
        first.reverse()
    if bad == "cal":
        p["cal"][0].reverse()
    if bad == "swap":
        p["tables"]["H"] = first[1]["tables"]["Q"]
    if bad == "shift":
        p["shifts"][0] += 1
    if bad == "quota":
        p["tables"]["Q"] = {k: "IT" for k in N}
    if bad == "name":
        p["order"][0][0] = p["order"][8][0]
    if bad == "extra":
        p["tables"]["hint"] = {}
    if bad == "ok":
        assignment(plan)
    else:
        with pytest.raises(ValueError):
            assignment(plan)


@pytest.mark.parametrize("a", ARMS)
@pytest.mark.parametrize("lag", [0, 6000])
def test_clock(a, lag):
    from experiments.E022.schedule import schedule
    from experiments.E022.entry import Table, measure
    from experiments.E021.live import Timers

    t = Table(schedule()[0]["blocks"][0]["tables"][a])

    class Clock:
        now = 100

        def __call__(self):
            return self.now

    f = Clock()

    def pick(label, read):
        f.now += lag
        return read(label)

    seen = []

    def call(kind, rows):
        seen.append(kind)
        f.now += 9
        if kind == "D1":
            return [[(1, 200000), (2, 100000)] for _ in rows], {}
        return [[1 if r["x"] == [3] else 0] + [0] * len(r["paths"]) for r in rows], {}

    x = measure(
        "N01",
        "N01",
        0,
        8,
        {"N01" + c: [j] for j, c in enumerate("ABCD", 2)},
        call,
        t,
        Timers(f, f, f),
        pick,
    )
    assert x["lookups"] == 1 and x["entry"] == [100, 100 + lag]
    assert x["body"]["seen"]["N01A"] == 100 + lag
    assert x["body"]["rounds"][0]["mode"] == ("L" if t.data["N01"] == "L" else "A")
    assert x["body"]["tokens"]["N01A"] == [0]
    if t.data["N01"] == "IT":
        assert x["body"]["rounds"][1]["slots"] == (["N01C", "N01B"] if lag else [None, "N01B"])


def test_intervene():
    from experiments.E022.matrix import intervention

    event = intervention()
    assert event[1:] == ["target_read", 17, "N01C"]


def test_same():
    from experiments.E022.matrix import cases

    rows = list(cases())
    assert len(rows) == 472 and len(set(k for k, *_ in rows)) == 472
    assert (
        sum(
            a == "Q" and t.data == dict(next(table for _, _, arm, table in rows if arm == "H").data)
            for _, _, a, t in rows
        )
        == 8
    )
