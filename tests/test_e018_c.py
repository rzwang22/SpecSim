import pytest


def test_inventory():
    from experiments.E018.freeze import freeze

    d = freeze()
    assert len(d["jobs"]) == 513
    assert len(d["keys"]) == 337
    assert len(d["cal"]) == 85 and len(d["copies"]) == 16
    assert len(d["order"]) == 15
    for a, n, s in [("D1", 251, 164), ("V", 262, 173)]:
        jobs = [j for j in d["jobs"] if j["stage"] == a]
        assert len(jobs) == n and len({str(j["logical"]) for j in jobs}) == s


@pytest.mark.parametrize(
    "bad", ["calls", "zero", "missing", "block", "order", "answer", "copy", "stage"]
)
def test_clock(bad):
    from experiments.E018.bench import fixture, prices

    data = fixture()
    if bad == "missing":
        data["records"].pop()
    else:
        x = data["records"][0]
        if bad == "calls":
            x["ns"]["calls"] = 0
        if bad == "zero":
            x["ns"]["total"] = 0
        if bad == "block":
            x["block"] = 0
        if bad == "order":
            x["rep"] = 5
        if bad == "answer":
            x["answer"] = "unknown"
        if bad == "copy":
            data["records"].append(x)
        if bad == "stage":
            x["ns"]["extra"] = True
    with pytest.raises(ValueError):
        prices(data)


def test_scaling():
    from experiments.E018.bench import fixture, prices

    a = prices(fixture())
    assert len(a) == 3 and all(len(x["ticks"]) == 337 for x in a.values())


def test_round():
    from experiments.E018.bench import round_price

    assert round_price(10001, 10000) == 5001
    assert round_price(1, 100000) == 1


def test_ranking():
    from experiments.E018.cost import rank

    assert rank([-2, -2, 1]) == "uncertain" and rank([0, 0, 0]) == "tie"
    assert rank([0, -1, -1]) == "uncertain" and rank([1, 2, 3]) == "L"
    assert rank([-1, -1, -1]) == "IT"
