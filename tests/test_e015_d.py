from copy import deepcopy
import pytest
from experiments.E015.inputs import arguments, run
from experiments.E013.work import read, DATA
from experiments.E015.bounds import certificate
from pathlib import Path

K = (0, 3000, "equal", "S01", 125, "alternate")


def sample():
    return run(arguments("online/0-3000-equal-S01-125-alternate", "S01", 3000, 125, rule="alternate"))[
        0
    ]


def mutate(x, kind):
    log = x["events"]

    def one(name, j=1):
        return next(e for e in log if e["event"] == name and e["step"] == j)

    if kind == "slot":
        one("step")["slots"]["A"].reverse()
    if kind == "H":
        one("route")["H"][0] += 1
    if kind == "band":
        one("route")["band"] += 1
    if kind == "mask":
        log[0]["routing"]["rule"] = dict(kind="mask", mask=255)
    if kind == "first":
        one("route")["charge"] = 125
    if kind == "free":
        one("route", 2)["charge"] = 0
    if kind == "early":
        next(e for e in log if e["stage"] == "D")["t_us"] -= 1
    if kind == "leak":
        one("target_read")["event"] = "draft_read"
    if kind == "skip":
        log.remove(next(e for e in log if e["stage"] == "D"))
    if kind == "shape":
        one("start")["execution"]["S"] += 1
    if kind == "source":
        one("start")["execution"]["source"] = "global"
    if kind == "read":
        one("target_read")["t_us"] -= 1
    if kind == "repeat":
        one("select", 2)["picks"] *= 2
    if kind == "registration":
        x["registrations"][0]["t_us"] += 1


@pytest.mark.parametrize(
    "kind", "slot H band mask first free early leak skip shape source read repeat registration".split()
)
def test_mutate(kind):
    from specsim.route_replay import replay
    from experiments.E015.reference import verify

    x = sample()
    verify(K, 0, x)
    replay(x["events"])
    mutate(x, kind)
    with pytest.raises(ValueError):
        verify(K, 0, x)
    if kind != "registration":
        with pytest.raises(ValueError):
            replay(x["events"])


def test_selfconsistent():
    from specsim.route_replay import replay
    from experiments.E015.reference import verify

    x = sample()

    def edit(o):
        if type(o) == list:
            for z in o:
                edit(z)
        if type(o) == dict:
            if "prompt" in o and o.get("request_id") == "S01A":
                o["prompt"] = "altered"
            for z in o.values():
                edit(z)

    edit(x)
    replay(x["events"])
    with pytest.raises(ValueError):
        verify(K, 0, x)


def test_reorder():
    from specsim.route_replay import replay
    from experiments.E015.reference import verify

    x = sample()
    v = x["events"]
    j = next(i for i, e in enumerate(v) if e["event"] == "target_read")
    v[j : j + 4] = v[j + 2 : j + 4] + v[j : j + 2]
    for i, e in enumerate(v, 1):
        e["seq"] = i
    assert replay(v)["registrations"] == x["registrations"]
    verify(K, 0, x)


@pytest.mark.parametrize(
    "which", ["absent", "duplicate", "threshold", "path", "coincident", "omit-proof"]
)
def test_cert(which):
    from experiments.E015.independent import validate

    c = read(DATA.parent / "E015/bounds.gz")
    i = next(x for x in c if x["domain"] == "R" and x["flow"] == "S08" and x["d"] == 4902)
    if which == "absent":
        c.pop()
    if which == "duplicate":
        c[-1] = c[0]
    if which == "threshold":
        i["threshold"] = "37"
    if which == "path":
        i["paths"][4] = i["paths"][0]
    if which == "coincident":
        i["proofs"][1] = i["proofs"][2]
    if which == "omit-proof":
        i["proofs"].pop()
    with pytest.raises(ValueError):
        validate(c)


@pytest.mark.parametrize(
    "kind", ["tree", "miss", "receipt", "double", "same", "zero", "gap", "bad_mask", "W-end"]
)
def test_edges(kind):
    from specsim.route_replay import replay
    from specsim.routing import execute, manifest

    a = arguments("probe", "S01", 3000, 125, rule="S")
    if kind == "gap":
        a["requests"] = [dict(a["requests"][0], private_target="")]
    if kind == "W-end":
        a = arguments("probe", "S01", 3000, 125, rule="alternate")
        a["requests"] = [*a["requests"][:2], dict(a["requests"][2], arrival_us=4836)]
    plan = (
        manifest(a, [dict(step=1, stage="tree", members=["S01A", "S01B"], roots=["", ""], action=[])])
        if kind in ("tree", "miss", "receipt", "double", "zero")
        else None
    )
    a["deadlines"] = {r["id"]: a["deadlines"][r["id"]] for r in a["requests"]}
    l, j = execute(**a, plan=plan)
    ref = replay(l, plan)
    assert ref["registrations"] == j
    if kind == "gap":
        assert ref["facts"]["n"]["complete"] == 0
        l[-1]["covered"] = True
    if kind == "bad_mask":
        l[0]["routing"]["rule"]["mask"] = True
    if kind == "same":
        next(e for e in l if e["event"] == "route" and e["step"] == 2)["charge"] = 125
    if kind == "tree":
        plan["actions"][0]["roots"][0] = "z"
    if kind == "miss":
        plan = None
    if kind == "zero":
        next(e for e in l if e["event"] == "start")["duration_us"] = 0
    if kind == "receipt":
        l.remove(next(e for e in l if e["event"] == "receipt"))
    if kind == "double":
        rec = next(e for e in l if e["event"] == "receipt")
        l.insert(rec["seq"], deepcopy(rec))
        for n, e in enumerate(l, 1):
            e["seq"] = n
    if kind == "W-end":
        next(e for e in l if e["stage"] == "W" and e["event"] == "start")["destination"] = "A"
    with pytest.raises(ValueError):
        replay(l, plan)


@pytest.mark.parametrize("what", ["tie", "split", "id", "missing"])
def test_publication(what):
    from experiments.E015.audit import publication

    root = DATA.parent / "E015"
    import json

    masks = json.loads((root / "masks.json").read_bytes())
    online = read(root / "online.gz")
    if what == "tie":
        masks["4902"]["mask"] = 1
    if what == "split":
        online[0]["split"] = "hold"
    if what == "id":
        online[0]["vs"]["S"]["slower"] = ["other"]
    if what == "missing":
        del online[0]["ok"]
    with pytest.raises(ValueError):
        publication(root, online, masks)
