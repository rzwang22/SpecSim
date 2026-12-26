"""CPU-independent controls for the second E025 measurement path."""

from itertools import product

import pytest
from experiments.E023.integrity import digest


def test_orders():
    from experiments.E025 import audit

    assert len(audit.order(0)) == 48
    for s in range(1, 7):
        plan = audit.order(s)
        assert [x["uid"] for x in plan[:6]] == [[s, "warm", i] for i in range(6)]
        assert [x["uid"] for x in plan[6:]] == [[s, "run", i] for i in range(96)]
        groups = set()
        for i in range(6, 102, 4):
            a, b, c, d = plan[i : i + 4]
            f, r = a["flow"], a["rule"]
            j = ("A", "L", "IT").index(r) * 8 + int(f[0]) - 1
            assert "".join(x["arm"] for x in (a, b, c, d)) == ("KUUK" if (j + s - 1) % 2 else "UKKU")
            assert [x["mirror"] for x in (a, b, c, d)] == [0, 0, 1, 1]
            groups.add((f, r))
        assert len(groups) == 24


@pytest.mark.parametrize(
    "issue",
    [
        "valid",
        "other_pad",
        "sibling",
        "second",
        "first",
        "cross",
        "layer",
        "offset",
        "pmax",
        "pad_key",
        "past",
        "logit",
        "mask_hook",
        "boolean",
        "projection",
        "terminated",
    ],
)
def test_layer_binding(issue):
    from experiments.E025 import audit

    # A continues from c=2. B is cold, so it must never see physical columns 0 or 1.
    context, paths = [[10, 11, 12], [20, 21]], [[[31], [32]], []]
    pos = [[2, 3, 3], [0, 1, 0]]
    see = [[[0, 1, 2], [0, 1, 2, 3], [0, 1, 2, 4]], [[2], [2, 3], [4]]]
    a = [[digest([i, j]) for j in range(6)] for i in range(5)]
    b = [[digest([i + 5, j]) for j in range(6)] for i in range(2)]
    data = dict(
        ids=[[12, 31, 32], [20, 21, 0]],
        pos=pos,
        see=see,
        projection=[2, 3, 50304],
        layers=[[i, 2, 3, 5, digest(pos), digest(see)] for i in range(6)],
        kv=[
            dict(rows=a, keep=[0, 1, 2, 4], written=a[:3] + a[4:]),
            dict(rows=b, keep=[2, 3], written=b[:]),
        ],
    )
    old = {"a": [row[:] for row in a[:2]]}
    if issue == "other_pad":
        data["ids"][1][-1] = 3
    elif issue == "sibling":
        see[0][2].insert(3, 3)
    elif issue == "second":
        data["kv"][0]["keep"][-1] = 3
        data["kv"][0]["written"][-1] = a[3]
    elif issue == "first":
        data["kv"][0]["written"][-1] = a[3]
    elif issue == "cross":
        old["a"] = b
    elif issue == "layer":
        a[0][2], a[0][3] = a[0][3], a[0][2]
    elif issue == "offset":
        pos[0][-1] += 1
    elif issue == "pmax":
        pos[1][0] = 2
    elif issue == "pad_key":
        see[1][0].insert(0, 0)
    elif issue == "past":
        data["layers"][3][1] -= 1
    elif issue == "logit":
        data["ids"][0][0] = 11
    elif issue == "mask_hook":
        data["layers"][2][-1] = digest(None)
    elif issue == "boolean":
        pos[1][0] = False
    elif issue == "projection":
        data["projection"][-1] = 50277
    elif issue == "terminated":
        old["b"] = a[:2]
    args = (data, context, paths, [2, 0], [[0, 2], [0]], ["a", "b"], old, "s0/r1", "K")
    if issue in ("valid", "other_pad"):
        assert audit.proof(*args) == {"a": a[:3] + a[4:], "b": b}
    else:
        with pytest.raises(ValueError, match="s0/r1"):
            audit.proof(*args)


@pytest.mark.parametrize("issue", ["ok", "top", "mass", "offset", "same", "max", "nan", "near", "bool"])
def test_logits(issue):
    from experiments.E025 import audit

    top = [[1, 5.0, 2, 4.0] for _ in range(3)]
    delta = [[0, 1.0, 1.0] for _ in range(3)]
    if issue == "top":
        top[0][2] = 1
    elif issue == "mass":
        top[0][3] = 6.0
    elif issue == "offset":
        delta[0][0] = 50277
    elif issue == "same":
        delta[0][0] = 1
    elif issue == "max":
        top[0][1] = 6.0
    elif issue == "nan":
        delta[1][1] = float("nan")
    elif issue == "near":
        for row in top:
            row[3] = 4.9999
    elif issue == "bool":
        top[1][0] = True
    if issue in ("near", "ok"):
        assert audit.warning(top, delta, "f") is (issue == "near")
    else:
        with pytest.raises(ValueError):
            audit.warning(top, delta, "f")


@pytest.mark.parametrize("issue", ["ok", "backward", "thread", "process", "bool", "wall"])
def test_ordered_window(issue):
    from experiments.E025.audit import span

    x = [20, 11, 6, 7, 13, 21]
    if issue == "ok":
        assert span(x, [20, 10, 5], "run") == [21, 13, 7]
        return
    index, value = {
        "backward": (0, 19),
        "thread": (1, 9),
        "process": (3, 4),
        "bool": (1, True),
        "wall": (5, 20),
    }[issue]
    x[index] = value
    with pytest.raises(ValueError):
        span(x, [20, 10, 5], "run")


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_independent_estimand(delta):
    from experiments.E025 import audit

    rows = [
        (s, r, f * 4, b, m, [1, 10 + (delta if r == "L" and b == "U" else 0), 1, 1, 1, 1])
        for s, r, f, b, m in product(range(1, 7), ["A", "L", "IT"], "12345678", "UK", (0, 1))
    ]
    x = audit.estimate(rows, "new", False)
    assert x["primary"] == str(8 * delta)
    assert x["extra"] == [str(8 * delta), "0"]
    assert x["arms"]["L"]["sensitive"] is (delta > 0)
    assert x["arms"]["L"]["mirror"] == [str(8 * delta)] * 2
    assert x["arms"]["L"]["loo"] == [str(8 * delta)] * 6
    assert x["arms"]["A"]["parts"]["K"] == [n * 96 for n in [1, 10, 1, 1, 1, 1]]
    for bad in (rows[1:], rows + [rows[0]], rows[1:] + [rows[-1]]):
        with pytest.raises(ValueError):
            audit.estimate(bad, "new", False)
