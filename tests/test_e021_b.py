import pytest
import itertools
from collections import Counter


@pytest.mark.parametrize(
    "category,chosen", [("N01", "IT"), ("N03", "L"), ("N06", "L"), ("N08", "L"), ("N05", "IT")]
)
def test_public(category, chosen):
    from experiments.E021.route import Router
    from experiments.E021.mapping import freeze

    p = freeze()["two"]
    h = Router(p)
    p[category] = "A"
    assert h(category) == chosen
    with pytest.raises(TypeError):
        h(category, "future")
    with pytest.raises(TypeError):
        h.table[category] = "A"


@pytest.mark.parametrize("name", ["X", "", None, True, ["N01"]])
def test_unknown(name):
    from experiments.E021.route import Router
    from experiments.E021.mapping import freeze

    with pytest.raises(ValueError):
        Router(freeze()["two"])(name)


@pytest.mark.parametrize("how", ["dup", "missing", "foreign", "A"])
def test_catalogue(how):
    from experiments.E021.route import Router
    from experiments.E021.mapping import freeze

    v = list(freeze()["two"].items())
    if how == "dup":
        v.append(v[0])
    if how == "missing":
        v.pop()
    if how == "foreign":
        v[-1] = ("other", "IT")
    if how == "A":
        v[-1] = ("N08", "A")
    with pytest.raises(ValueError):
        Router(v)


def test_balance():
    from experiments.E021.schedule import schedules
    from experiments.E021.mapping import N

    plans = schedules()
    seen = {f: [] for f in N}
    for session in plans:
        pos = Counter()
        for b in session["blocks"]:
            assert len(b["order"]) == 64 and len(b["cal"]) == 5
            assert len({v[0] for v in b["order"]}) == 8
            assert len({tuple(u[1] for u in b["order"][j : j + 4]) for j in range(0, 64, 8)}) >= 6
            for j in range(0, 64, 8):
                seq = b["order"][j : j + 8]
                assert [u[1] for u in seq[:4]] == [u[1] for u in seq[4:]][::-1]
                for k, (f, a, r) in enumerate(seq):
                    pos[f, a, k % 4] += 1
                for n in [0, 4]:
                    seen[seq[0][0]].append(tuple(u[1] for u in seq[n : n + 4]))
        assert len(pos) == 128 and set(pos.values()) == {3}
    for v in seen.values():
        assert sorted(v) == sorted(itertools.permutations(["A", "L", "IT", "H"]))


class Fake:
    def __init__(self):
        self.n = 100

    def __call__(self):
        return self.n


def test_nesting():
    from experiments.E021.live import Timers

    log = []

    def tick(n):
        def read():
            log.append(n)
            return 5

        return read

    c = Timers(tick("W"), tick("T"), tick("P"))
    assert c.close(c.open()) == [5] * 6
    assert "".join(log) == "WTPPTW"


@pytest.mark.parametrize("delay", [0, 2, 6000])
def test_delay(delay):
    from experiments.E021.live import Timers, execute

    f = Fake()
    seen = []

    def route(label):
        seen.append(label)
        f.n += delay
        return "IT"

    def call(k, members):
        if k == "D1":
            f.n += 3
            return [[(1, 240000), (2, 230000)] for _ in members], dict(
                total=3, forward=1, read=1, calls=1, head=2
            )
        duration = 9 if f.n == 100 + delay else 6
        f.n += duration
        return [[0] * (1 + len(z["paths"])) for z in members], dict(
            total=duration, forward=duration - 2, read=1, calls=1, head=len(members)
        )

    x = execute("N01", "H", 0, "N03", 1, {f"N01{c}": [2] for c in "ABCD"}, call, route, Timers(f, f, f))
    assert x["body"]["delivery"]["N01A"][0] - x["window"][0] == 9 + delay
    assert x["window"][-1] - x["window"][0] == 18 + delay
    assert seen == ["N03"] and x["arm"] == "H" and x["body"]["arm"] == "IT"
    assert x["entry"][1] - x["entry"][0] == delay


def test_real_slot_change():
    from experiments.E021.live import Timers, execute

    def play(delay):
        f = Fake()

        def route(label):
            f.n += delay
            return "IT"

        def call(k, members):
            f.n += 9
            if k == "D1":
                return [[(1, 200000), (2, 100000)] for _ in members], dict(
                    total=9, forward=7, read=1, calls=1, head=1
                )
            return [[1 if z["x"] == [3] else 0] + [0] * len(z["paths"]) for z in members], dict(
                total=9, forward=7, read=1, calls=1, head=1
            )

        x = execute(
            "N01",
            "H",
            0,
            "N03",
            8,
            {"N01" + c: [j] for j, c in enumerate("ABCD", 2)},
            call,
            route,
            Timers(f, f, f),
        )
        return x["body"]["rounds"][1]["slots"]

    assert play(0) == [None, "N01B"]
    assert play(6000) == ["N01C", "N01B"]


def test_sim():
    from experiments.E021.route import simulate

    x = simulate("N01", "H", "N03")
    y = simulate("N01", "H", "N01")
    assert x[0]["chosen"] == "L" and y[0]["chosen"] == "IT"
    assert x[2]["actions"][0] == "L" and y[2]["actions"][0] == "A"


def test_fixed_versus_oracle():
    from experiments.E021.metrics import gains

    v = gains([dict(A=99, L=10, IT=14, H=11), dict(A=99, L=18, IT=10, H=11)])
    assert v["G"] == 1 and v["block_mean"] == -1 and v["oracle_gap"] == 2
    assert v["tie_fee"] * 8 == 1
    t = gains([dict(A=0, L=0, IT=0, H=0)])
    assert t["relative"] is None and t["G"] == 0 and t["fixed"] == ["L", "IT"]
    assert gains([dict(A=0, L=5, IT=5, H=7)])["tie_fee"] is None


@pytest.mark.parametrize(
    "limit,cut,done,state",
    [
        (0, 22, False, "zero"),
        (2, 20, False, "unknown"),
        (2, 21, False, "censored_miss"),
        (2, 20, True, "pass"),
    ],
)
def test_slo(limit, cut, done, state):
    from experiments.E021.metrics import sla

    assert sla([10] if limit else [], 10, 10, limit, cut, done)["state"] == state
