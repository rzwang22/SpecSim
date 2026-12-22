import pytest
from fractions import Fraction as Q
from experiments.E022.format import N, ARMS
from experiments.E022.schedule import schedule


def fixture(i=0):
    p = schedule()[0]["blocks"][i]
    costs = {f: dict(I=100, L=80 if p["tables"]["H"][f] == "L" else 110, H=100, Q=100) for f in N}
    return costs, p


@pytest.mark.parametrize("bad", ["swap", "missing", "extra", "zero", "bool", "ok"])
def test_panel(bad):
    from experiments.E022.analysis import contrasts

    c, p = fixture()
    if bad == "swap":
        c["N01"]["Q"] = 1.1
    if bad == "missing":
        del c["N08"]
    if bad == "extra":
        c["N05"]["future"] = 7
    if bad == "bool":
        c["N01"]["H"] = False
    if bad == "zero":
        c = {f: dict.fromkeys(ARMS, 0) for f in N}
    if bad in ("zero", "ok"):
        r = contrasts(c, p["tables"])
        assert r["J"] == 0
        if bad == "ok":
            assert r["D"] == Q(225, 4)
            assert r["K"] == 30 * len(set(p["chosen"]) - {"N03", "N06", "N08"})
        else:
            assert r["relative"] is None
    else:
        with pytest.raises(ValueError):
            contrasts(c, p["tables"])


@pytest.mark.parametrize("mode", ["same", "diff", "conflict", "reverse", "one", "missing", "output"])
def test_verdict(mode):
    from experiments.E022.analysis import contrasts, verdict

    blocks = []
    for sess in schedule():
        for p in sess["blocks"]:
            costs, _ = fixture()
            t = p["tables"]
            for match, value in [(True, 25), (False, -5)]:
                candidates = [f for f in N if (t["Q"][f] == t["H"][f]) == match]
                if not candidates:
                    continue
                amt = {
                    "same": 20 if match else 0,
                    "diff": 0 if match else 10,
                    "conflict": value,
                    "reverse": -25 if match else 15,
                    "one": -2 if sess["session"] == 1 else 6,
                }.get(mode, value)
                costs[candidates[0]]["Q"] += amt
            blocks.append(contrasts(costs, t))
    if mode == "missing":
        blocks.pop()
    r = verdict(blocks, mode != "output")
    if mode in ("output", "missing"):
        assert "support" not in r and r["status"] != "complete"
    else:
        assert r["J"] == r["J_same"] + r["J_diff"] == r["D"] + r["K_D"] + r["J_K"]
        assert r["support"] == (mode == "diff")
        if mode == "same":
            assert r["J"] == 20
        if mode == "one":
            assert r["J"] > 0 and not r["consistent"]
        if mode == "reverse":
            assert r["J"] < 0


@pytest.mark.parametrize("a,delta", [("H", 5), ("Q", -5), ("I", 0), ("L", 0)])
def test_effect(a, delta):
    from experiments.E022.analysis import effect

    assert effect(a, 20, 10) == delta
    assert effect(a, 20, 10, 56) == Q(delta, 56)


@pytest.mark.parametrize(
    "paths,first,late", [([10, 20], None, 0), ([10, 21], 2, 1), ([11, 20], 1, 1), ([10], None, 0)]
)
def test_deadline(paths, first, late):
    from experiments.E022.analysis import deadline

    u = deadline(paths, 10, 10)
    assert u["first"] == first and u["late"] == late


@pytest.mark.parametrize("mode", ["twice", "save"])
def test_interrupt(tmp_path, monkeypatch, mode):
    from experiments.E022 import collect
    from experiments.E022.post import status
    from experiments.E021.live import Timers

    attempts = {}
    p = schedule()[0]["blocks"][0]
    invoked = []

    def fail(*args):
        invoked.append(1)
        raise OSError("probe")

    if mode == "twice":
        with pytest.raises(OSError):
            collect.run_block(
                1, p, tmp_path, dict.fromkeys(p["cal"][0]), fail, Timers(), None, [0, 0, 0], attempts
            )
        assert (
            attempts == {"22001": 2} and len(invoked) == 2 and len(list(tmp_path.glob("failed*"))) == 2
        )
    else:
        monkeypatch.setattr(collect, "calibration", lambda *args: None)
        monkeypatch.setattr(collect, "denominator", lambda *args: 1)
        monkeypatch.setattr(collect, "add_keys", lambda x: None)
        monkeypatch.setattr(collect, "save", fail)
        calls = []

        def measure(*args):
            calls.append(1)
            return {}

        with pytest.raises(OSError):
            collect.run_block(1, p, tmp_path, {}, None, Timers(), measure, [0, 0, 0], attempts)
        assert len(calls) == 64 and attempts == {"22001": 1} and len(invoked) == 1
    assert status(tmp_path)["status"] != "complete"
