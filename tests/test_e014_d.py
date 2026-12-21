from experiments.E013.work import read
from specsim.context import Curve
from copy import deepcopy
from functools import cache
from pathlib import Path
import pytest
from experiments.E014.matrix import trial, rate, label, summary

P = (4902, "equal", "Y", "S01", "tree_rate", 0)


@cache
def clean():
    return trial(*P)


def get(log, name):
    return next(e for e in log if e["event"] == name)


def damage(kind):
    log, calls = deepcopy(clean())
    e = next(t for t in log if t["event"] == "start" and t["stage"] == "V")
    b = e["execution"]
    s = get(log, "select")["analysis"]
    if kind in ["S", "mS", "pad", "P", "head", "band"]:
        b[kind] += 1
    if kind in ["r", "H"]:
        b[kind][0] += 1
    if kind in ["g", "C0", "H0"]:
        s[kind] += 1
    if kind == "order":
        e["members"].reverse()
    if kind == "pick":
        s["winner"]["ids"][0][0] = "S01B"
    if kind == "key":
        s["winner"]["key"][0][0] = 9
    if kind == "rep":
        s["representatives"].append(s["representatives"][0])
    if kind == "D":
        get(log, "start")["duration_us"] += 1
    if kind == "V":
        e["duration_us"] += 1
    if kind == "payment":
        b["source"] = "member"
    if kind == "fallback":
        b["fallback"] = not b["fallback"]
    if kind == "price":
        s["winner"]["V"] += 1
    if kind == "barrier":
        i = log.index(e)
        j = log.index(get(log, "release"))
        log[i], log[j] = log[j], log[i]
    if kind == "coherent":
        old = next(t for t in log if t["event"] == "release" and t["stage"] == "V")["t_us"]
        e["duration_us"] += 1
        b["ticks"] += 1
        for t in log:
            if t["t_us"] >= old:
                t["t_us"] += 1
    if kind == "same_tick_ok":
        start = log.index(get(log, "target_read"))
        end = log.index(get(log, "returned"))
        vals = log[start:end]
        log[start:end] = sorted(vals, key=lambda r: r["request_id"], reverse=True)
    for j, t in enumerate(log, 1):
        t["seq"] = j
    return log, calls


@pytest.mark.parametrize("checker", ["input", "replay"])
@pytest.mark.parametrize(
    "name",
    "H r S mS pad P head band g C0 H0 order pick key rep D V payment fallback price barrier coherent clean same_tick_ok".split(),
)
def test_semantics(name, checker):
    from experiments.E014.reference import verify
    from specsim.context_replay import reconstruct

    log, jobs = damage(name)

    def check():
        return verify(label(P), log, jobs) if checker == "input" else reconstruct(log)["summary"]

    if name in ("clean", "same_tick_ok"):
        assert check() == summary(log, jobs)
    else:
        with pytest.raises(ValueError):
            check()


def test_model_origin():
    from experiments.E014.reference import verify
    from specsim.context_replay import reconstruct

    c = list(rate(0).cells)
    c[4] = (4712, "bin")
    log, jobs = trial(*P, curve=Curve(tuple(c)))
    assert reconstruct(log)["summary"] == summary(log, jobs)
    with pytest.raises(ValueError):
        verify(label(P), log, jobs)


def test_hidden():
    def change(x):
        z = x["requests"][0]
        z["private_target"] = "␃"

    a, jobs = clean()
    b, other = trial(*P, transform=change)
    i = next(i for i, p in enumerate(zip(a, b)) if p[0] != p[1])
    assert a[i]["event"] == b[i]["event"] == "target_read" and jobs[:2] == other[:2]


@pytest.mark.parametrize("kind", "late saved count dup extra missing block alias exchange".split())
def test_domain(kind):
    from experiments.E014.reference import relations

    p = Path("results/E014/tables")
    rows = read(p / "cells.gz")
    pairs = read(p / "comparisons.gz")
    if kind == "late":
        next(x for _, x in rows if x["late"])["late"]["S01A"] = 999
    if kind == "saved":
        pairs[0]["saved"] = ["bad"]
    if kind == "count":
        pairs[0]["n"] += 1
    if kind == "dup":
        rows[0] = rows[1]
    if kind == "extra":
        pairs.append(pairs[-1])
    if kind == "missing":
        rows.pop()
    if kind == "block":
        rows[0][0] = "999" + rows[0][0]
    if kind == "alias":
        pairs[0]["control"] = pairs[0]["id"]
    if kind == "exchange":
        rows[0][1], rows[1][1] = rows[1][1], rows[0][1]
    with pytest.raises(ValueError):
        relations(rows, pairs)


def test_no_refill_after_local_clip():
    from specsim.context_replay import reconstruct

    log, jobs = trial(2000, "equal", "F", "S07", "efficiency")
    assert reconstruct(log)["summary"] == summary(log, jobs)


def test_shortcut_tie_is_not_strict_loss():
    import json
    from experiments.E014.reference import scan

    pub = Path("results/E014/tables")
    tie = next(
        x
        for x in read(pub / "cuts.gz")
        if x["case"].startswith("S04-fixed-efficiency-") and x["step"] == 14
    )
    assert tie["pruned"]["r"] == [1, 3] and tie["best"]["r"] == [2, 2]
    assert tie["flags"] == [False, False, False]
    scan(pub, json.loads((pub / "checks.json").read_bytes()))
