from pathlib import Path
import pytest
from experiments.E013.work import read
from experiments.E018.event_check import inspect

DATA = Path("results/E020")


@pytest.mark.parametrize(
    "tag",
    [
        "ok",
        "den",
        "missing",
        "duplicate",
        "late",
        "clock",
        "outer",
        "overlap",
        "order",
        "identity",
        "rep",
        "cal",
        "calls",
        "head",
        "binding",
        "token",
        "mode",
        "badS",
        "cut",
        "early",
        "calltime",
        "freeze",
        "extra",
        "bool",
        "duplicate_token",
    ],
)
def test_actual(tag):
    from experiments.E020.actual import check_block

    v = read(DATA / "cpu/20001.gz")[0]
    x = v["runs"][1]
    r = x["rounds"][0]
    d = r["d"]
    if tag == "den":
        v["den"] += 1
    if tag == "missing":
        v["runs"].pop()
    if tag == "duplicate":
        v["runs"][4] = x
    if tag == "late":
        x["seen"]["N07C"] += 1
    if tag == "clock":
        x["origin"] = x["end"]
    if tag == "outer":
        d["ns"]["total"] = d["done"] - d["start"] + 1
    if tag == "overlap":
        d["selected"] = r["v"]["start"] + 1
    if tag == "order":
        v["cal"].reverse()
    if tag == "identity":
        x["flow"] = "N01"
    if tag == "rep":
        x["rep"] = 1
    if tag == "cal":
        v["cal"][0][4][0][0] += 1
    if tag == "calls":
        d["ns"]["calls"] = True
    if tag == "head":
        d["ns"]["head"] -= 1
    if tag == "binding":
        r["slots"].reverse()
    if tag == "token":
        r["out"][0][0] += 1
    if tag == "mode":
        r["mode"] = "A"
    if tag == "badS":
        d["choice"]["N"] += 1
    if tag == "cut":
        x["delivery"]["N07B"].pop()
    if tag == "early":
        x["admit"]["N07D"] = x["origin"]
    if tag == "calltime":
        r["v"]["ns"]["read"] = r["v"]["ns"]["total"]
    if tag == "freeze":
        v["freeze"] = x["origin"]
    if tag == "extra":
        x["future"] = 1
    if tag == "bool":
        v["cal"][0][1] = False
    if tag == "duplicate_token":
        d["edges"][0][1] = d["edges"][0][0]
    if tag == "ok":
        check_block(v, 20001, 0)
    else:
        with pytest.raises(ValueError):
            check_block(v, 20001, 0)


@pytest.mark.parametrize(
    "tag",
    [
        "ok",
        "swap",
        "dropW",
        "early",
        "key",
        "s",
        "cancel",
        "registration",
        "dependency",
        "block",
        "wrongW",
    ],
)
def test_event(tag):
    from experiments.E020.oracle import verify

    case = "N06-IT-S-19003-750"
    x = read(DATA / "examples" / (case + ".gz"))[0]
    data = read(DATA / "bounds.gz")[0]
    es = x["events"]

    def pick(name, stage=None):
        return next(e for e in es if e["event"] == name and (not stage or e["stage"] == stage))

    if tag == "swap":
        j = es.index(pick("pending"))
        es[j], es[j + 1] = es[j + 1], es[j]
        es[j]["seq"], es[j + 1]["seq"] = j + 1, j + 2
    if tag == "dropW":
        es.remove(pick("start", "W"))
    if tag == "early":
        pick("select")["t_us"] -= 1
    if tag == "key":
        pick("start", "V")["physical_key"] = "0" * 64
    if tag == "s":
        es.remove(pick("start", "S"))
    if tag == "cancel":
        pick("release", "S")["event"] = "cancel"
    if tag == "registration":
        x["registrations"].pop()
    if tag == "dependency":
        v = next(e for e in es if e["event"] == "start" and e["stage"] == "V" and e["deps"])
        assert v["deps"] == ["2.A.S"]
        v["deps"] = []
    if tag == "block":
        es[0]["terms"]["block"] = 19002
    if tag == "wrongW":
        pick("start", "W")["duration_us"] -= 1
    if tag in ("ok", "swap"):
        assert inspect(x, {}) == verify(case, x, data["prices"])
    else:
        with pytest.raises(ValueError):
            verify(case, x, data["prices"])
        if tag != "block":
            with pytest.raises(ValueError):
                inspect(x, {})


@pytest.mark.parametrize(
    "tag", ["ok", "header", "row", "extra", "missing", "swap", "float", "permutation"]
)
def test_tables(tag):
    from experiments.E020.oracle import tsv

    rows = ["a\tb", "x\t1", "y\t2"]
    if tag == "header":
        rows[0] = "a\ta"
    if tag == "row":
        rows[-1] = rows[1]
    if tag == "extra":
        rows.append("z\t3")
    if tag == "missing":
        rows.pop()
    if tag == "swap":
        rows[0] = "b\ta"
    if tag == "float":
        rows[1] = "x\t1.0"
    if tag == "permutation":
        rows[1:] = rows[:0:-1]
    if tag in ("ok", "permutation"):
        tsv(rows, "a b", [["x", 1], ["y", 2]])
    else:
        with pytest.raises(ValueError):
            tsv(rows, "a b", [["x", 1], ["y", 2]])


@pytest.mark.parametrize("tag", ["ok", "block", "copy", "rep", "round", "separate", "budget"])
def test_tariff(tag):
    from experiments.E020.rates import rates, inputs

    w, bank = inputs()
    b = 19001
    rates0 = read(DATA / "bounds.gz")[0]["prices"]
    if tag == "copy":
        c = next(iter(w["copies"]))
        k = w["copies"][c]
        bank[b][k] = bank[b][c]
    if tag == "block":
        bank[b] = bank[b + 1]
    if tag == "rep":
        k = next(iter(w["keys"]))
        bank[b][k][0] = bank[b][k][1]
    if tag == "round":
        rates0["R+19001"][next(iter(w["keys"]))] += 1
    if tag == "separate":
        rates0["R+19001"] = rates0["Rsep19001"]
    if tag == "budget":
        rates0["R+19001"]["extra"] = 1
    if tag == "ok":
        rates(w, bank, rates0)
    else:
        with pytest.raises(ValueError):
            rates(w, bank, rates0)


def test_cancellation():
    from experiments.E020.infer import losses

    x = losses([[1, 2], [2, 1]], [[2, 1], [1, 2]], ["L", "IT"])
    assert x["hits"] == 0 and x["uniform"] == 0 and x["local"] == 2 and x["oracle"] == 1
    assert losses([[0, 0]], [[0, 0]], ["L", "IT"])["relative"] is None
