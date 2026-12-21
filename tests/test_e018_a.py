import pytest
from experiments.E017.hand import setup
from specsim.switching import execute as old


def split(**values):
    from specsim.priced import execute

    kw = setup("IT", 125, False, None)
    kw.pop("fees")
    return execute(**kw, **values)


def test_split():
    x = split(d_quote=1994, d_exec=1000)
    log = x["events"]
    assert log[-1]["t_us"] == 15967
    assert next(e for e in log if e["event"] == "select")["winner"]["T"] == 6858
    assert [e["duration_us"] for e in log if e["event"] == "start"] == [
        4864,
        125,
        1000,
        4864,
        125,
        4989,
    ]


@pytest.mark.parametrize("key", ["d_quote", "d_exec"])
@pytest.mark.parametrize("value", [False, 0, -1, 1.0, True])
def test_cost(key, value):
    with pytest.raises(ValueError):
        split(**({"d_quote": 1994} | {key: value}))


@pytest.mark.parametrize("r", ["L", "IT", "A"])
def test_old(r):
    from experiments.E018.inputs import config
    from specsim.priced import execute, project
    from experiments.E017.matrix import config as prior

    k = ("orig", "4902", 500, "S02", "equal", r)
    a = config("S02", r, 1994, 1994, 500, case="compare")
    assert project(execute(**a), old_fees=prior(k)["fees"]) == old(**dict(prior(k), case="compare"))
    assert execute(**a) == execute(**a, reverse=True)


@pytest.mark.parametrize(
    "f,d,r,n",
    [
        ("S02", 718, "L", 109091),
        ("S02", 719, "L", 104686),
        ("S02", 718, "IT", 107655),
        ("S02", 719, "IT", 103967),
    ],
)
def test_s02(f, d, r, n):
    from experiments.E018.inputs import config
    from specsim.priced import execute

    x = execute(**config(f, r, d, d, 0))
    assert x["events"][-1]["t_us"] == n
    assert sum(e["event"] == "begin" for e in x["events"]) == (18 if d == 718 else 17)
    b = next(e for e in x["events"] if e["step"] == 9 and e["event"] == "select")
    assert b["winner"]["N"] == (2072 if d == 718 else 2494)
    assert b["margin"] == b["winner"]["N"] * b["runner"]["T"] - b["runner"]["N"] * b["winner"]["T"]


@pytest.mark.parametrize("r,j", [("L", 12), ("IT", 13)])
def test_s03(r, j):
    from experiments.E018.inputs import config
    from specsim.priced import execute

    a, b = [execute(**config("S03", r, d, d, 0))["events"] for d in [2116, 2117]]
    assert b[-1]["t_us"] - a[-1]["t_us"] == 28
    assert [
        next(e for e in x if e["event"] == "select" and e["step"] == j)["winner"]["N"] for x in [a, b]
    ] == [2171, 2526]


def test_proof():
    from experiments.E018.segments import scan

    s = scan()
    assert len(s["scan"]) == 1901
    assert [s["scan"][i - 700][1:] for i in [718, 719, 1994]] == [
        [176, 4435, 24226],
        [885, 4408, 24919],
        [-10590, -30017, -6956],
    ]
    assert s["segments"][-1]["delta"] == [[7356, -9, 11], [23821, -27, 16], [42894, -25, 35]]
