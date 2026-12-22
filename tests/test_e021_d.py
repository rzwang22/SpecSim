import json, pytest
from pathlib import Path
from copy import deepcopy
from functools import cache
from experiments.evidence import read

ROOT = Path("results/E021")
CPU = ROOT / "cpu"


@cache
def original():
    return read(CPU / "s1/21001.gz")[0]


@pytest.mark.parametrize(
    "op",
    "ok reused label rep clock key attempt order omit den early entry endpoint charged wrong paid mode duplicate count lookup spoof token".split(),
)
def test_trace(op):
    from experiments.E021.oracle import block

    z = deepcopy(original())
    x, y = z["runs"][:2]
    assert x["arm"] == "IT" and y["arm"] == "H"
    o = y["body"]
    r = o["rounds"][0]
    if op == "reused":
        z["runs"][1] = dict(x, arm="H", lookups=1)
    if op == "label":
        y["category"] = "N05"
    if op == "rep":
        o["rep"] = 1
    if op == "clock":
        y["forwards"][0][3] += y["window"][4]
    if op == "key":
        y["keys"][0][2] = "b" * 64
    if op == "attempt":
        z["attempt"] = 2
    if op == "order":
        z["runs"][:2] = [y, x]
    if op == "omit":
        z["runs"].pop()
    if op == "den":
        z["den"] += 1
    if op == "early":
        y["entry"][0] = o["origin"] - 1
    if op == "entry":
        y["entry"][1] = r["boundary"] + 1
    if op == "endpoint":
        y["window"][-1] += 1
    if op == "charged":
        r["v"]["ns"]["total"] += r["v"]["done"] - r["v"]["start"]
    if op == "wrong":
        y["chosen"] = "A"
    if op == "paid":
        y["route_cost"] = 1
    if op == "mode":
        o["rounds"][1]["mode"] = "A"
    if op == "duplicate":
        z["cal"][1] = z["cal"][0]
    if op == "count":
        y["lookups"] = True
    if op == "lookup":
        y["lookups"] = 2
    if op == "spoof":
        r["v"]["ns"]["forward"] += 1
    if op == "token":
        r["out"][0][0] += 1
    if op == "ok":
        assert len(block(z, 21001)[1]) == 64
    else:
        with pytest.raises(ValueError):
            block(z, 21001)


@pytest.mark.parametrize("op", ["ok", "alias", "mirror", "future", "fee", "state", "missing", "header"])
def test_protocol(op):
    from experiments.E021.oracle import protocol

    t = json.loads(Path("experiments/E021/plan.json").read_bytes())
    b = t["sessions"][0]["blocks"][0]
    if op == "alias":
        t["mapping"]["two"]["N04"] = "A"
    if op == "mirror":
        b["order"][7] = b["order"][0]
    if op == "future":
        t["mapping"]["future"] = {}
    if op == "fee":
        t["primary"]["fee"] = 10
    if op == "state":
        t["primary"]["estimator"] = "mean(min)"
    if op == "missing":
        t["sessions"][1]["blocks"].pop()
    if op == "header":
        t["schema"] = "legacy"
    if op == "ok":
        protocol(t)
    else:
        with pytest.raises(ValueError):
            protocol(t)


@pytest.mark.parametrize(
    "op",
    [
        "ok",
        "oracle",
        "route",
        "omitted",
        "arm",
        "opportunity",
        "session",
        "slo",
        "missing",
        "head",
        "den",
        "timing",
        "flips",
        "entry",
    ],
)
def test_table(op):
    from experiments.E021.audit import table

    z = json.loads((ROOT / "summary.json").read_bytes())
    a = z["primary"]
    b = z["table"][0]
    t = (ROOT / "blocks.tsv").read_text()
    d = read(ROOT / "detail.gz")
    if op == "oracle":
        a["G"] = a["block_mean"]
    if op == "route":
        b["H_M"] = 0
    if op == "omitted":
        z["table"].pop()
    if op == "arm":
        a["fixed"] = ["A"]
    if op == "opportunity":
        z["decomposition"]["fixed_M"] = 0
    if op == "session":
        z["sessions"].reverse()
    if op == "slo":
        z["overall"]["H"]["tiered"]["late_n"] = 0
    if op == "missing":
        d[0]["exchange"]["IT"]["ttft"]["worse"] = []
    if op == "head":
        t = t.replace("IT-H\tL-H", "L-H\tIT-H")
    if op == "den":
        b["den"] = 1
    if op == "timing":
        b["largest"][8][3] = 0
    if op == "flips":
        b["flips"][0] += 1
    if op == "entry":
        z["entry"]["H"] = 0
    if op == "ok":
        table(z, t, d)
    else:
        with pytest.raises(ValueError):
            table(z, t, d)


@pytest.mark.parametrize("op", ["ok", "incomplete", "unknown", "attempt", "extra"])
def test_missing(op):
    from experiments.E021.oracle import inventory

    done = read(CPU / "s1/end.gz")[0]
    names = {p.name for p in (CPU / "s1").iterdir()}
    if op == "incomplete":
        names.remove("21002.gz")
    if op == "unknown":
        done["error"] = "interrupted"
    if op == "attempt":
        done["attempts"]["21001"] = 2
    if op == "extra":
        names.add("failed-21001-1.gz")
    if op == "ok":
        inventory(done, names, 1)
    else:
        with pytest.raises(ValueError):
            inventory(done, names, 1)


def test_new_output(tmp_path):
    from experiments.E021.oracle import block
    from experiments.E021.post import assess
    from experiments.E013.work import save
    import shutil

    tmp = tmp_path / "cpu"
    shutil.copytree(CPU, tmp)
    z = deepcopy(original())
    x = next(
        r["body"]
        for r in z["runs"]
        if r["arm"] == "H" and r["body"]["flow"] == "N01" and r["body"]["rep"] == 0
    )
    t = x["rounds"][16]
    assert x["tokens"]["N01C"][-1] == 873
    t["out"][0][0] = t["v"]["pred"][0][0] = x["tokens"]["N01C"][-1] = 874
    p = tmp / "s1/21001.gz"
    p.unlink()
    save(p, [z])
    status = assess(tmp, "E021")
    assert status["status"] == "incomparable" and status["counts"]["visited"] == 1
    assert status["first_output"][:6] == [21001, "N01", "H", 0, 17, "N01C"]
    assert any(c[2] == "output" for u in block(z, 21001)[1] for c in u["bad"])
