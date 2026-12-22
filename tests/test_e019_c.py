from pathlib import Path
import pytest
from experiments.E013.work import read


def test_coverage():
    from experiments.E019.freeze import bridge

    assert bridge() == [192, 192, 9, 183, 5, 103]


def test_freeze():
    from experiments.E019.freeze import freeze
    from experiments.E019.engine import ROOT

    w, z = freeze()
    assert [w] == read(ROOT / "work.gz") and z == read(ROOT / "prediction.gz")
    assert len(w["copies"]) == 32 and len(w["cal"]) == 85 and len(w["order"]) == 15


def test_collect():
    from experiments.E019.collect import corpus

    a = corpus()
    assert len(a) == 32
    for y in a.values():
        assert y["full"] == y["tokens"] and len(y["draft"]) == len(y["tokens"]) <= 12


@pytest.mark.parametrize("a", ["A", "L", "IT"])
def test_three(a):
    from experiments.E019.engine import trial
    from experiments.E018.event_check import inspect
    from experiments.E019.bench import actual

    for b, z in actual().items():
        raw, x = trial("N01", a, b, 0, z["ticks"])
        assert inspect(raw, {}) == x
        assert (x["jobs"]["D1"] == 0) == (a == "A")


@pytest.mark.parametrize("where", ["total", "at", "done", "answer", "calls", "key"])
def test_damage(where):
    from experiments.E019.bench import load, prices

    data = load()
    rec = data["records"][-1]
    if where == "done":
        rec["done"] = rec["at"]
    elif where == "key":
        rec["name"] = data["records"][0]["name"] + "extra"
    elif where == "answer":
        rec["answer"] = "!"
    elif where == "at":
        rec["at"] = True
    else:
        rec["ns"][where] = -1
    with pytest.raises(ValueError):
        prices(data)
