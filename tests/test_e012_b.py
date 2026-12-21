import pytest
from experiments.E012.codec import pack, unpack
from specsim.budget import Pick
from specsim.online import simulate


def event(log, kind):
    return [e for e in log if e["event"] == kind]


def root():
    from experiments.E012.collect import tree
    calls = []

    def ask(ids, k):
        calls.append(ids)
        vals = {(42,): [(31, .6), (17, .35)], (42, 31): [(9, .6)], (42, 17): [(23, .8)]}
        edges = [dict(id=i, rank=j, logit=p, p=p, u=int(p*1e6))
                 for j, (i, p) in enumerate(vals[tuple(ids)], 1)]
        return dict(edges=edges, raw=[e["id"] for e in edges], margin=.25, boundary=.25)

    r = tree("A", "example", [42], [], 3, ask)
    assert calls == [[42], [42,31], [42,17]]
    return r


def fixture(target=(17,23,41), name="A", at=0):
    from experiments.E012.adapter import publish
    drafts, scores = publish([root()], "A", "example", 3)
    for p in ([17], [17,23], [17,24]):
        drafts[pack(p)] = []
        scores[pack(p)] = []
    return dict(id=name, method="tree", private_target=pack(target), limit=3, budget=3, depth=2,
                capacity=4, arrival_us=at, drafts=drafts, scores=scores)


def play(r, *paths):
    def force(v):
        for o in v.offers:
            for p in paths:
                for a in o.options:
                    if a.node.path == pack(p):
                        yield Pick(a, 2)
    return simulate([r], selector=force, batch_budget=3)


def test_legacy_eos():
    assert pack([0]) == "␃"


def test_scores():
    from experiments.E012.adapter import publish
    drafts, scores = publish([root()], "A", "example", 3)
    assert {tuple(unpack(p)):q for p,q in scores[""]} == {(31,):600,(17,):350,(31,9):360,(17,23):280}
    _, rank = publish([root()], "A", "example", 3, "rank")
    assert dict(rank[""])[pack([17,23])] == 180


@pytest.mark.parametrize("p,count,why,tokens", [
    ([[31],[31,9]],0,"correction",[17]), ([[17],[17,23]],2,"bonus",[17,23,41]),
    ([[17]],1,"bonus",[17,23])])
def test_real_selection(p,count,why,tokens):
    log = play(fixture(), *p)
    assert event(log,"select")[0]["rows"] == 1 + len(p)
    assert len(event(log,"verdict")[0]["matched"]) == count
    assert event(log,"verdict")[0]["reason"] == why
    assert unpack(event(log,"commit")[0]["prefix"]) == tokens
    assert unpack(event(log,"stop")[0]["prefix"]) == [17,23,41]


def test_counterfactual():
    args = ([17],[17,23])
    a = play(fixture(), *args)
    b = play(fixture([17,24,41]), *args)
    diff = next(x for x,y in zip(a,b) if x != y)
    assert diff["event"] == "target_read" and diff["offset"] == 1
    assert len(event(b,"verdict")[0]["matched"]) == 1
    assert event(b,"verdict")[0]["reason"] == "correction"
    assert unpack(event(b,"draft_read")[1]["snapshot"]["prefix"]) == [17,24]


@pytest.mark.parametrize("target", [[0],[17,0],[17,23,0]])
def test_stop(target):
    log = play(fixture(target), [17], [17,23])
    assert event(log,"stop")[0]["reason"] == "eos"
    assert len(event(log,"pending")) == 4
    assert len(event(log,"target_read")) == len(target)


def test_last_eos():
    from experiments.E012.collect import tree
    def ask(ids,k):
        return dict(edges=[dict(id=i,u=500000) for i in [0,1][:k]])
    for prefix, branches in [([], [[], [1]]), ([4,2],[[]])]:
        t = tree("A", "example", [7], prefix, 3, ask)
        assert [q["branch"] for q in t["queries"]] == branches
    r = fixture()
    r["scores"][""] = [[pack([0]), 500]]
    r["drafts"][""] = [pack([0])]
    assert event(play(r,[0]),"verdict")[0]["reason"] == "correction"


def test_two():
    rs = [fixture(),fixture(name="B",at=2)]
    log = simulate(rs, m=2, selector="efficiency", batch_budget=4)
    assert {e["request_id"]:unpack(e["prefix"]) for e in event(log,"stop")} == {r["id"]:[17,23,41] for r in rs}


def test_gaps():
    r = fixture()
    assert not event(play(r),"gap")
    del r["drafts"][pack([17,23])]
    assert event(play(r),"gap")[0]["reason"] == "draft_uncovered"
    assert event(play(fixture([17])),"gap")[0]["reason"] == "target_uncovered"


@pytest.mark.parametrize("kind", ["owner","prefix","q","duplicate","parent","mass","boolean","frozen"])
def test_defect(kind):
    from experiments.E012.adapter import publish
    r = root()
    qs = r["queries"]
    e = qs[0]["edges"][0]
    if kind == "owner": r["id"] = "B"
    if kind == "prefix": r["binding"] = "stale"
    if kind == "q": qs[1]["edges"][0]["q"] = 600
    if kind == "duplicate": e["id"] = 17
    if kind == "parent": qs[1]["branch"] = [17]
    if kind == "mass": e.update(q=900,u=900000,p=.9)
    if kind == "boolean": e["id"] = True
    if kind == "frozen": r["accepted"] = 1
    with pytest.raises(ValueError):
        publish([r], "A", "example", 3)
