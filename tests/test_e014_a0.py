import pytest
from experiments.E013 import precision as p, audit as a
from experiments.E014.gaps import maximum, mutate


@pytest.mark.parametrize(
    "bad", "duplicate block unique frequency sequence selection value extra swap reverse".split()
)
def test_semantics(tmp_path, bad):
    folder = mutate(tmp_path, bad)
    if bad == "reverse":
        assert a.independent(a.DATA / "timing", folder)["pooled"] == 4902
        assert a.digest(folder / "summary.gz") != a.digest(a.DATA / "offline/summary.gz")
    else:
        with pytest.raises(ValueError):
            a.independent(a.DATA / "timing", folder)


@pytest.mark.parametrize("bad", "duplicate missing extra wrongpolicy reorder".split())
def test_scenarios(bad):
    rec = a.lines(a.DATA / "priced/scenarios.jsonl.gz")
    books = a.dec(a.DATA / "priced/ledgers.json")
    if bad == "reorder":
        a.scenario_domain(rec[::-1], books, True)
        return
    if bad == "duplicate":
        rec[0] = rec[1]
    if bad == "missing":
        rec.pop()
    if bad == "extra":
        rec.append(dict(rec[0], grid="new"))
    if bad == "wrongpolicy":
        rec[1]["policy"] = "wrong"
    with pytest.raises(ValueError):
        a.scenario_domain(rec, books, True)


def test_mixed():
    batch, i, signature = p.resolve(maximum())
    assert i == 0 and [len(x["x"]) for x in batch] == [9, 11]
    assert batch[0]["prefix"] == [253, 1072, 2408] and batch[1]["id"] == "S08B"
    assert len(signature) == 64
    rows = a.lines(a.DATA / "model/work.jsonl.gz")
    other = next(r for r in rows if r[2] == 4 and r[1] != maximum()[1])
    assert p.resolve(other)[2] != signature
    for r in [
        max((r for r in rows if r[5]), key=lambda r: r[11]),
        *(x["row"] for x in a.dec(a.DATA / "model/model.json")["fp64"]),
    ]:
        ms, j, _ = p.resolve(r)
        assert ms[j]["id"] == r[3] and len(ms[j]["prefix"]) == r[4]


@pytest.mark.parametrize(
    "bad", "missing duplicate context neighbor path source row member prefix case order".split()
)
def test_binding(bad):
    r = maximum()
    group = next(
        x for x in a.lines(a.DATA / "work.jsonl.gz") if (x["case"], x["step"]) == tuple(r[1:3])
    )
    groups = [group]
    if bad == "duplicate":
        groups.append(group)
    if bad == "missing":
        groups.clear()
    if bad == "context":
        group["members"][0]["x"][0] += 1
    if bad == "neighbor":
        group["members"][1]["paths"] = []
    if bad == "prefix":
        group["members"][0]["prefix"][0] += 1
    if bad == "order":
        group["members"].reverse()
    if bad == "source":
        r[0] = "full"
    if bad == "path":
        r[5] = [999]
    if bad == "row":
        r[6] += 1
    if bad == "member":
        r[3] = "S01B"
    if bad == "case":
        r[1] = "missing"
    with pytest.raises(ValueError):
        p.resolve(r, groups)
