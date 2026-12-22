import pytest
from experiments.E019 import collect
from experiments.E013.work import read, save
from experiments.E019.probe import requests, execute, replay
from experiments.E018.matrix import vector
from experiments.E019.checks import stats, verdict


@pytest.mark.parametrize("tag", ["mass", "raw", "boundary", "bool", "dup", "mask"])
def test_production_snapshot(tmp_path, monkeypatch, tag):
    data = read(collect.ROOT / "trace.gz")
    z = data[0]["target"][0]
    if tag in ("mass", "bool"):
        z["edges"][0].update(p=True if tag == "bool" else 1, u=1000000)
    if tag == "boundary":
        z["boundary"] += 1
    if tag == "raw":
        z["raw"] = [50304]
    if tag == "dup":
        data[0]["draft"][0]["raw"] = [50278] * 2
    if tag == "mask":
        z["raw"] = [50278]
    save(tmp_path / "trace.gz", data)
    monkeypatch.setattr(collect, "ROOT", tmp_path)
    load = collect.corpus.__wrapped__
    if tag == "mask":
        assert len(load()) == 32
    else:
        with pytest.raises(ValueError):
            load()


@pytest.mark.parametrize("fn", [vector, stats])
def test_missing_summary(fn):
    x = requests(1)
    x["requests"][0]["private_target"] = ""
    z = replay(execute(**x, secondary=x["deadlines"])["events"])
    with pytest.raises(ValueError):
        fn(z)


@pytest.mark.parametrize(
    "w", [[("x", 1), ("x", 2)], {"x": False}, {"x": 0}, {"x": 2.0}, {"x": -1}, {"z": 1}]
)
def test_reference_weights(w):
    u = {"x": {"IT": 1, "L": 1}}
    with pytest.raises(ValueError):
        verdict(u, u, w)
