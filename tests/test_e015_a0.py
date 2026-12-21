import pytest
from copy import deepcopy
from experiments.E014.matrix import AR, T, summary, trial
from experiments.E015.gaps import sample
from experiments.E013.work import DATA, read
from specsim.context_replay import reconstruct

PUB = DATA.parent / "E014"


@pytest.mark.parametrize("p,first,cut", [(AR, 4864, 9728), (T, 9766, 9766)])
def test_cut(p, first, cut):
    log, jobs = sample(p)
    with pytest.raises(ValueError):
        summary(log, jobs)
    r = reconstruct(log)["summary"]
    assert r["ok"] == [] and r["ttft"] == {"S01A": first} and r["latency"] == {} and r["drain"] == cut
    assert r["mean"] is r["p95"] is None


@pytest.mark.parametrize("count", [0, 1, 2])
def test_zero(count):
    log, jobs = sample(count=count, limit=0)
    r = summary(log, jobs)
    assert r == reconstruct(log)["summary"]
    assert len(r["ok"]) == len(r["latency"]) == len(r["ttft"]) == int(count == 2)
    if count < 2:
        assert r["p95"] is r["mean"] is None and r["drain"] == 64 * count


@pytest.mark.parametrize(
    "kw,state,j",
    [
        ({}, "unknown", None),
        ({"first": 4864, "period": 4864}, "unknown", None),
        ({"first": 4864, "period": 4863}, "censored_miss", 2),
        ({"first": 1}, "censored_miss", 1),
        ({"target": 0}, "unknown", None),
        ({"target": 0, "first": 1}, "censored_miss", 1),
        ({"policy": T, "missing": True, "first": 1}, "censored_miss", 1),
        ({"limit": 1, "eos": True}, "pass", None),
        ({"target": 12, "first": 1}, "late", 1),
        ({"limit": 0}, "zero", None),
    ],
)
def test_states(kw, state, j):
    log, jobs = sample(**kw)
    from specsim.outcomes import outcomes
    from experiments.E015.facts import independent

    r = outcomes(log)
    assert r == independent(log)
    x = r["people"]["S01A"]
    assert (x["state"], x["first_late"]) == (state, j)
    assert (x["response"] is not None) == (state in ["pass", "late"])
    assert r["n"]["complete"] == int(state in ["pass", "late"])
    assert reconstruct(log)["summary"]["ok"] == (["S01A"] if state == "pass" else [])


@pytest.mark.parametrize(
    "p,act",
    [(AR, {1: []})]
    + [
        ("tree_rate", a)
        for a in [
            {999: []},
            {"1": []},
            {True: []},
            {0: []},
            {1: None},
            [(1, []), (1, [])],
            {1: [["bad", "a"]]},
            {1: [["S01A", "a"], ["S01A", "a"]]},
        ]
    ],
)
def test_invalid(p, act):
    with pytest.raises(ValueError):
        trial(4902, "equal", "Y", "S01", p, force=act)


def test_empty_selection():
    l, _ = trial(4902, "equal", "Y", "S01", "tree_rate", force={1: []})
    assert next(x for x in l if x["event"] == "select")["picks"] == []
    with pytest.raises(ValueError):
        reconstruct(l)


@pytest.mark.parametrize("kind", "empty subset receipt duplicate extra switch tokens both".split())
def test_full(kind):
    from experiments.E014.bounds import verify_full

    r = read(PUB / "bounds.gz")
    if kind == "empty":
        r = []
    if kind == "subset":
        r = r[:1]
    if kind == "receipt":
        del r[-1]["receipts"]
    if kind == "duplicate":
        r[0] = r[1]
    if kind == "extra":
        r[0]["d"] = 4
    if kind == "switch":
        r[0]["receipts"] = r[1]["receipts"]
    if kind == "tokens":
        r[0]["fast"][0]["tokens"][0][0] += 1
    if kind == "both":
        r[0]["fast"], r[0]["receipts"]["fast"] = r[1]["fast"], r[1]["receipts"]["fast"]
    with pytest.raises(ValueError):
        verify_full(r)


@pytest.mark.parametrize("n", range(8))
def test_legacy(n):
    from experiments.E015.authorize import authorize, proof

    run = (read(PUB / "tables/S01.gz") + read(PUB / "tables/examples.gz"))[n]
    if n in (0, 1, 4, 7):
        with pytest.raises(ValueError):
            reconstruct(run["events"])
        plan = proof(n)
        assert authorize(n, run, plan)["registrations"] == run["registrations"]
        for k in ("step", "roots", "members", "action", "input_sha", "case"):
            bad = deepcopy(plan)
            bad[k] = None
            with pytest.raises(ValueError):
                authorize(n, run, bad)
    else:
        assert reconstruct(run["events"])["registrations"] == run["registrations"]


def test_compare():
    from experiments.E015.diagnostic import compare

    row = ["full", "full", 1, "r", 0, [], 4, 2, 2, 1.0, 1.0, 0.0, 0.0, 2]
    alt = row.copy()
    alt[11] = 0.1
    d = compare([row, row], [alt, row])
    assert d["numeric"] == 1 and d["first"]["index"] == 0 and d["identity"] == 2
    with pytest.raises(ValueError):
        compare([row], [], strict=True)
    with pytest.raises(ValueError):
        compare([row], [alt], strict=True)


@pytest.mark.parametrize(
    "kind", "ok duplicate alias wrongphase wrongrid wrongroot missing twice digest malformed".split()
)
def test_permit(kind):
    from specsim.intervention import Permits

    row = dict(step=1, stage="tree", members=["a"], roots=["v"], action=[["a", "vx"]])
    plan = dict(case="trial", input_sha="0" * 64, actions=[row])
    if kind == "duplicate":
        plan["actions"].append(row)
    if kind == "alias":
        row["step"] = True
    if kind == "wrongphase":
        row["stage"] = "V"
    if kind == "wrongrid":
        row["members"] = ["b"]
    if kind == "wrongroot":
        row["roots"] = ["x"]
    if kind == "digest":
        plan["input_sha"] = "1" * 64
    if kind == "malformed":
        row["action"] = None

    def go():
        permits = Permits(plan, "trial", "0" * 64, ["a"], 2)
        if kind != "missing":
            assert permits.take(1, "tree", ["a"], ["v"]) == row
            if kind == "twice":
                permits.take(1, "tree", ["a"], ["v"])
        permits.close()

    if kind == "ok":
        go()
    else:
        with pytest.raises(ValueError):
            go()


def test_dynamic_unspent():
    with pytest.raises(ValueError, match="unconsumed"):
        trial(4902, "equal", "Y", "S01", "tree_rate", force={45: []})
