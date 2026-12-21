import pytest
from test_e017_a import sample, go, add, act, find


@pytest.mark.parametrize("tau", [0, 125, 1000])
@pytest.mark.parametrize("hit", [True, False])
def test_hand(tau, hit):
    from experiments.E017.hand import run

    for rule, n in (
        dict(A=14717, L=13841, I=11847 + tau, IT=11847 + tau)
        if hit
        else dict(A=14717, L=20699, I=18705 + tau, T=18705 + tau, IT=16711 + 2 * tau)
    ).items():
        log = run(rule, tau, hit)["events"]
        assert log[-1]["t_us"] == n
        if hit and rule in ("I", "IT"):
            assert [x["tokens"] for x in find(log, "commit")] == [["a"], ["b", "c"]]
            assert [x["duration_us"] for x in find(log, "start", "W")] == ([tau] if tau else [])


@pytest.mark.parametrize(
    "when,tau,total,actions",
    [
        (18000, 0, 22864, "ALAA"),
        (18000, 1000, 23575, "ALAA"),
        (11847, 124, 21823, "ALAA"),
        (11847, 125, 16949, "ALA"),
        (11847, 126, 16951, "ALA"),
    ],
)
def test_arrivals(when, tau, total, actions):
    from experiments.E017.hand import run

    log = run("IT", tau, False, when)["events"]
    assert log[-1]["t_us"] == total and act(log) == actions


def test_any():
    from experiments.E017.hand import mixed

    x, y = mixed()
    assert [a["events"][-1]["t_us"] for a in (x, y)] == [11694, 16558]
    assert act(y["events"]) == "ALA"


@pytest.mark.parametrize(
    "p,q,rate",
    [(None, None, 0), ("L", None, -1), ("L", "L", -2), ("L", "A", 0), ("A", "A", 2), (None, "A", 1)],
)
def test_formula(p, q, rate):
    from experiments.E017.hand import saving

    for w in (0, 997, 1994, 1995):
        assert saving(1994, w, p, q) == 1994 + rate * w


def test_interaction():
    from experiments.E017.hand import interaction

    assert interaction({"L": 6, "I": 7, "IT": 8, "T": 9}, "I") == -2
    assert interaction({"L": 6, "C": 7, "CT": 8, "T": 5}, "C") == 2
