from copy import deepcopy
from fractions import Fraction as F
from pathlib import Path
from functools import cache
import pytest
from experiments.E023.integrity import ROOT, one, exact, same, wire
from experiments.E023.audit import text
from experiments.E024 import analysis, stats_ref


@cache
def sample():
    p = next(exact(ROOT / "schedule.gz"))["blocks"][0]
    z = one(ROOT / "cpu/s1/23001.gz")
    return p, z


@pytest.mark.parametrize("side", ["reader", "oracle"])
@pytest.mark.parametrize(
    "case",
    "id swap duplicate raw key choice mirror denominator type retry point short complete".split(),
)
def test_cpu(side, case):
    from experiments.E024 import reader, oracle

    m = reader if side == "reader" else oracle
    p, z = deepcopy(sample())
    r = z["runs"][0]
    if case == "id":
        r["uid"][-1] += 1
    if case == "swap":
        k = r["category"] + "B"
        from experiments.E022.oracle import inputs

        a = inputs()[0]
        r["sources"][k] = next(
            key
            for key in a
            if key != r["sources"][k] and len(a[key]["ids"]) == len(a[r["sources"][k]]["ids"])
        )
    if case == "duplicate":
        z["runs"][7] = r
    if case == "raw":
        r["window"][0] = 0
    if case == "key":
        r["keys"][0][2] = "a" * 64
    if case == "choice":
        next(t for t in r["body"]["rounds"] if t["d"])["d"]["choice"]["ids"].append(["wrong"])
    if case == "mirror":
        r["body"]["rep"] = 1
    if case == "denominator":
        z["den"] += 1
    if case == "type":
        r["lookups"] = True
    if case == "retry":
        z["attempt"] = 2
    if case in ["point", "short", "complete"]:
        if case != "complete":
            z["runs"] = z["runs"][:1]
        z.update(point=["run", len(z["runs"])], stopped=z["runs"][-1]["window"][-1], error="OSError")
        if case == "point":
            z["point"][1] = 0
        if case == "short":
            assert m.prefix(z, p, [0, 0, 0])[0] == z["stopped"]
            return
        with pytest.raises(ValueError):
            m.prefix(z, p, [0, 0, 0])
        return
    with pytest.raises(ValueError):
        m.parse(z, p, [0, 0, 0], 1, 1, False)


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("problem", "clock gain half same combo fixed omitted groups verdict".split())
def test_two_way(side, problem):
    from experiments.E024 import post, audit

    data = {
        (s, f, n): {
            a: (v, 90 + i + s + n)
            for i, (a, v) in enumerate(zip("ILHCTQ", ["IT", "L", "IT", "L", "L", "IT"]))
        }
        for s in range(1, 7)
        for f in ["1", "2"]
        for n in range(2)
    }
    groups = {"1": "g", "2": "g"}
    w = [["1", 0, "f", "T", 0, 1, "V", "k", 1, 1, 0, 1, 100, 50, 20, [], 100]]
    src, dst = (post, audit) if not side else (audit, post)
    x = src.score(data, groups, w, {})
    dst.confirm(x, data, groups, w, {})
    assert F(x["main"]["G"]) < 0
    if problem == "clock":
        x["main"]["W"][0] = "0"
    if problem == "gain":
        x["main"]["G"] = x["main"]["relative"]
    if problem == "half":
        x["contrast"]["Q"]["total"] = "1/2"
    if problem == "same":
        x["contrast"]["C"]["same"] = "0"
    if problem == "combo":
        x["contrast"]["C"]["combo"] = "1"
    if problem == "fixed":
        x["main"]["fixed"] = ["Q"]
    if problem == "omitted":
        x["omit"].pop()
    if problem == "groups":
        x["B"]["T"] = "42"
    if problem == "verdict":
        x["decision"]["positive"] = True
    with pytest.raises(ValueError):
        dst.confirm(x, data, groups, w, {})


@pytest.mark.parametrize("case", "negative invalid missing fault overwrite".split())
def test_post(tmp_path, case):
    from experiments.E024.post import transact

    target = tmp_path / "post"

    def build(stage):
        (stage / "partial").write_text("temp")
        if case == "invalid":
            raise ValueError("idle[1]")
        if case == "missing":
            (stage / "runs").read_bytes()
        return dict(status="complete", source="new", G="-1")

    def verify(stage):
        if case == "fault":
            raise ValueError("check")

    r = transact(target, build, verify)
    if case == "overwrite":
        with pytest.raises(FileExistsError):
            transact(target, build, verify)
    if case in ("invalid", "missing", "fault"):
        assert r["status"] == ("missing" if case == "missing" else "invalid")
        assert not (target / "partial").exists()
    else:
        assert r["G"] == "-1" and r["source"] == "new"


@pytest.mark.parametrize("case", "empty equal first position full negative".split())
def test_people(case):
    from experiments.E024 import people, individual
    from experiments.E022.analysis import person
    from experiments.E023.audit import timing

    k = "8761A"
    f = k[:-1]
    x = dict(den=5000, origin=0, admit={k: 0}, delivery={k: [14000, 20001]})
    v = timing(x, k)
    same(v, text(person(x, k)), "tick")
    assert v["equal"]["first"] == 2
    if case == "position":
        v["equal"]["first"] = 1
        with pytest.raises(ValueError):
            individual.verify_person(v, x, k)
        return
    if case == "empty":
        with pytest.raises(ValueError):
            people.summary([])
        return
    rows = []
    for j, dt in enumerate([1, -1, 6]):
        roles = {a: ["L", deepcopy(v)] for a in "ILHCTQ"}
        roles["T"][1]["ttft"] = str(14000 + dt)
        rows.append([[j + 1, 1, f, 0, k, "N08A"], roles])
    for mod in people, individual:
        h = mod.summary(rows)["I"]["occurrence"]["ttft"]
        assert h["mean"] == 2 and h["p95"] == 6 and h["worse"] == 2 and h["n"] == 3
    same(text(people.summary(rows)), text(individual.summary(rows)), "harm")


@pytest.mark.parametrize("action", ["fresh", "zero", "wrong", "frozen"])
def test_launch(action):
    from experiments.E024.strict import historical
    from experiments.E024.protocol import provenance
    from experiments.E023.audit import PRE, TREE

    if action == "fresh":
        assert provenance(dict(revision=PRE, tree=TREE), PRE, TREE, False) == "new"
    elif action == "frozen":
        assert provenance(dict(revision=PRE, tree=TREE), PRE, TREE, True) == "sealed"
    else:
        with pytest.raises(ValueError):
            provenance(
                dict(revision="0" * 40, tree=TREE if action == "zero" else "0" * 40),
                PRE,
                TREE,
                action != "zero",
            )


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("mode", ["hidden", "shuffle", "price"])
def test_blindness(side, mode, tmp_path):
    from experiments.E024 import isolation

    assert isolation.exercise(side, mode, tmp_path)


@pytest.mark.parametrize("side", ["reader", "oracle"])
def test_equal_length_B(side):
    from experiments.E024 import reader, oracle
    from experiments.E022.oracle import inputs

    p, z = sample()
    j = next(i for i, r in enumerate(z["runs"]) if r["category"][1] in "14628")
    r = deepcopy(z["runs"][j])
    k = r["category"] + "B"
    m = reader if side == "reader" else oracle
    table = inputs()[0]
    r["sources"][k] = next(
        v
        for v in table
        if v.endswith("B")
        and v != r["sources"][k]
        and len(table[v]["ids"]) == len(table[r["sources"][k]]["ids"])
    )
    with pytest.raises(ValueError):
        m.inspect_run(r, p["order"][j], p, r["uid"], [0, 0, 0], z["den"], False)
