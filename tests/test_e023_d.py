from copy import deepcopy
from functools import cache
from fractions import Fraction as Q
import pytest
from experiments.E023.integrity import ROOT, one, decode, exact, same
from experiments.E023.order import independent
from experiments.E023 import reader, oracle


@cache
def block():
    return one(ROOT / "cpu/s1/23001.gz")


@pytest.mark.parametrize(
    "corrupt",
    "source splice mirror key tag uid clock bool read mask admission sorting price order cal calkey retry other".split(),
)
def test_ledger(corrupt):
    z = deepcopy(block())
    r = z["runs"][0]
    x = r["body"]
    if corrupt == "source":
        r["sources"]["8527B"] = "N07B"
    if corrupt == "splice":
        r["elapsed"] = z["runs"][2]["elapsed"]
    if corrupt == "mirror":
        z["runs"][7] = deepcopy(r)
    if corrupt == "key":
        r["keys"][0][2] = r["keys"][2][2]
    if corrupt == "tag":
        r["category"] = "8561"
    if corrupt == "uid":
        r["uid"][-1] = 1
    if corrupt == "clock":
        r["forwards"][0][1] = -1
    if corrupt == "bool":
        r["attempts"] = True
    if corrupt == "read":
        r["tried"] = ["8761"]
    if corrupt == "mask":
        x["rounds"][1]["v"]["paths"].reverse()
    if corrupt == "admission":
        x["seen"]["8527C"] += 1
    if corrupt == "sorting":
        x["rounds"][1]["d"]["choice"]["ids"].reverse()
    if corrupt == "price":
        x["rounds"][1]["d"]["choice"]["S"] += 1
    if corrupt == "order":
        z["runs"][:2] = z["runs"][1::-1]
    if corrupt == "cal":
        z["cal"].pop()
    if corrupt == "calkey":
        z["cal"][0][0] = z["cal"][1][0]
    if corrupt == "retry":
        z.update(stopped=r["window"][-1], point=["run", 184], error="OSError")
    if corrupt == "other":
        z["runs"][2]["chosen"] = z["runs"][3]["chosen"]
    for m in (reader, oracle):
        with pytest.raises(ValueError):
            m.parse(z, independent()[0]["blocks"][0], [0, 0, 0], 1, 1, corrupt == "retry")


def test_registration():
    from experiments.E023.reference import compare, derive_case
    from experiments.E018.event_check import inspect

    raw = one(ROOT / "events/8561-L.gz")
    raw["registrations"][0]["t_us"] += 1
    with pytest.raises((ValueError, AssertionError)):
        compare("8561-L", raw, derive_case("8561", "L", "8561-L")[1])
    with pytest.raises((ValueError, AssertionError)):
        inspect(raw, {})


@pytest.mark.parametrize(
    "what",
    [
        "primary",
        "reference",
        "within",
        "groups",
        "mirror",
        "cost",
        "project",
        "session",
        "tie",
        "relative",
        "empty",
    ],
)
def test_two_sides(what):
    from experiments.E023.audit import verify_measures, estimates
    from experiments.E023.analysis import primary

    rows = list(exact(ROOT / "prices.gz", 5888))
    truth = estimates(rows)
    measure = decode((ROOT / "summary.json").read_bytes())["performance"]
    verify_measures(measure, truth)
    m = measure["main"]
    if what == "primary":
        m["G"] = "0"
    if what == "reference":
        truth["main"]["G"] = "0"
    if what == "within":
        m["G"] = m["within"]
    if what == "groups":
        m["G_count"] = m["G"]
    if what == "cost":
        m["D"] = m["J"]
    if what == "tie":
        m["fixed"] = ["I", "L"]
    if what == "relative":
        m["relative"] = "0"
    if what == "session":
        measure["sessions"]["1"]["J"] = "0"
    if what == "project":
        measure["flows"]["8561"]["loss"] = "1234567"
    if what == "mirror":
        measure["halves"]["1"]["G"] = m["G"]
    if what == "empty":
        del m["G"]
    with pytest.raises(ValueError):
        verify_measures(measure, truth)


@pytest.mark.parametrize("v", ["first", "peak", "late", "delivery", "wait", "ttft", "tiered"])
def test_individual(v):
    from experiments.E023.audit import timing
    from experiments.E022.analysis import person
    from experiments.E021.past import wire

    x = block()["runs"][0]["body"]
    i = x["flow"] + "B"
    expected = timing(x, i)
    actual = wire(person(x, i))
    same(actual, expected, "observation")
    if v in ("peak", "late", "first"):
        actual["equal"][v] = -1
    elif v == "tiered":
        actual[v]["first"] = 0
    elif v == "delivery":
        actual[v].pop()
    else:
        actual[v] = False
    with pytest.raises(ValueError):
        same(actual, expected, v)


def test_bound_git():
    from experiments.E023.audit import verify_objects

    verify_objects()


@pytest.mark.parametrize("suffix", [b"null\n", b"{}\n", b"\n", b"[]\n"])
def test_end(tmp_path, suffix):
    import gzip
    from experiments.E023.audit import compare_rows

    path = tmp_path / "work.gz"
    rows = [[0], [1]]
    path.write_bytes(gzip.compress(b"[0]\n[1]\n"))
    compare_rows(path, rows)
    with path.open("ab") as f:
        f.write(gzip.compress(suffix))
    with pytest.raises(ValueError):
        compare_rows(path, rows)


def test_boundary():
    from experiments.E023.audit import timing

    x = dict(origin=10, den=5000, delivery={"fC": [20010, 20010, 32011]}, admit={"fC": 6010})
    z = timing(x, "fC")
    assert z["equal"] == dict(peak="1", late=1, first=3)
    assert z["tiered"] == dict(peak="4001", late=2, first=1)


@pytest.mark.parametrize("which", ["production", "reference"])
def test_injection(which, monkeypatch):
    from experiments.E023 import audit, analysis

    rows = list(exact(ROOT / "prices.gz", 5888))

    def actual():
        return str(analysis.primary(rows)["G"])

    def check():
        return audit.estimates(rows)["main"]["G"]

    assert actual() == check()
    m, k = (analysis, "pool") if which == "production" else (audit, "estimate")
    original = getattr(m, k)

    def changed(*args):
        x = original(*args)
        return dict(x, G=x["G"] + 1)

    monkeypatch.setattr(m, k, changed)
    with pytest.raises(ValueError):
        same(actual(), check(), "injected")
