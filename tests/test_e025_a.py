"""Cache contract. No tokenizer, parameters or checkpoint."""

import pytest


def api():
    from experiments.E025 import cache

    return cache


P = [10, 11, 12]
T = [[21], [22], [22, 24]]


@pytest.mark.parametrize(
    "paths,pred,limit,out,keep,drop,final",
    [
        (T[:2], [22, 99, 31], 5, [22, 31], [0, 1, 2, 4], [3], []),
        (T[:2], [23, 9, 8], 5, [23], [0, 1, 2], [3, 4], []),
        (T, [22, 5, 24, 31], 5, [22, 24, 31], [0, 1, 2, 4, 5], [3], []),
        (T, [22, 5, 24, 31], 2, [22, 24], [0, 1, 2, 4], [3, 5], [5]),
        ([[0]], [0, 88], 2, [0], [0, 1, 2], [3], [3]),
        ([[21]], [0, 88], 2, [0], [0, 1, 2], [3], []),
        (T, [22, 9, 0, 99], 3, [22, 0], [0, 1, 2, 4], [3, 5], []),
    ],
)
def test_steps(paths, pred, limit, out, keep, drop, final):
    m = api()
    b = m.Cache("x")
    s = b.start("a", 1, "v", P, paths)
    assert b.prefix("a") == ()
    got = m.resolve(paths, pred, limit)
    assert got == out
    stop = out[-1] == 0 or len(out) == limit
    r = b.commit(s, got, stop)
    assert r == dict(
        before=0,
        after=2 + len(out),
        version=1,
        keep=keep,
        drop=drop,
        terminal=stop,
        terminal_drop=final,
    )
    assert b.prefix("a") == (() if stop else tuple(P + out[:-1]))
    with pytest.raises(ValueError):
        b.commit(s, got, stop)
    if not stop:
        t = b.start("a", 2, "w", P + out, [])
        assert t["c"] == len(P + out) - 1
        assert b.commit(t, [1], True)["keep"] == [0]
    with pytest.raises(ValueError):
        b.start("a", 3, "y", P + out + [1], [])


@pytest.mark.parametrize(
    "bad", [[[1, 2]], [[1], [1]], [[1], []], [[True]], [[1], [2, 3]], [[1], [0], [0, 1]]]
)
def test_bad_path(bad):
    with pytest.raises(ValueError):
        api().Cache(0).start("a", 1, "v", P, bad)


@pytest.mark.parametrize(
    "key", ["case", "owner", "work", "step", "version", "c", "context", "paths", "h"]
)
def test_identity(key):
    b = api().Cache(0)
    s = b.start("a", 1, "v", P, T)
    b.start("b", 1, "v", P, T[::-1][1:])
    with pytest.raises(ValueError):
        b.commit(dict(s, **{key: False}), [22], False)
    with pytest.raises(ValueError):
        b.commit(s, [21, 24, 31], False)
    with pytest.raises(ValueError):
        b.start("a", 1, "w", P, T)
    b.release("a")
    with pytest.raises(ValueError):
        b.commit(s, [22], False)
    assert b.commit(b.start("c", 2, "u", P, T), [21], True)["before"] == 0
    b.release("b")


def test_ar_retry():
    b = api().Cache(0)
    for i in range(3):
        s = b.start("a", i + 1, f"v{i}", P + [3] * i, [])
        assert s["h"] - s["c"] == [3, 1, 1][i]
        with pytest.raises(ValueError):
            b.commit(s, [], False)
        b.abort(s)
        assert len(b.prefix("a")) == s["c"]
        with pytest.raises(ValueError):
            b.start("a", i + 1, f"v{i}", P + [3] * i, [])
        t = b.start("a", i + 1, f"r{i}", P + [3] * i, [])
        b.commit(t, [3], i == 2)
        if i < 2:
            with pytest.raises(ValueError):
                b.start("a", i + 2, "bad", P + [3] * i + [4], [])
    assert not b.prefix("a")


def test_zero_and_gap():
    assert api().resolve([], [], 0) == []
    with pytest.raises(ValueError):
        api().resolve(T, [22, 3], 3)


def test_rows():
    m = api()
    # Equal token, distinct paths. Independent causal reference sees each row's own lineage.
    paths = [[22], [21], [22, 24], [21, 24]]
    w = m.shape([(3, 2, paths), (4, 0, [])])
    assert (w["visible_u"], w["visible_k"]) == (34, 31)
    a = m.layout(P, 2, paths, 4, 6)
    assert a["position"] == [2, 3, 3, 4, 4, 0]
    assert a["mask"] == [[0, 1, 4], [0, 1, 4, 5], [0, 1, 4, 6], [0, 1, 4, 5, 7], [0, 1, 4, 6, 8], [9]]
    for i, path in enumerate([[]] + paths):
        assert [a["keys"][j] for j in a["mask"][i]] == P + path
    for layer in (0, 1):
        assert a["tags"][layer][3] == [layer, P + [22, 24]]
        assert a["tags"][layer][4] == [layer, P + [21, 24]]

    # Weighted integer toy attention with a changing invalid area and a positive control
    def attend(bad, history):
        return m.toy([history, 11, bad, bad, 12, 22, 21, 24, 24, bad], a["mask"])[:5]

    assert attend(-1, 10) == attend(900, 10) != attend(-1, 13)
    assert attend(-1, 10)[3] != attend(-1, 10)[4]
    b = m.Cache(1)
    s = b.start("b", 1, 1, P, paths)
    assert b.commit(s, [21, 24, 11], False)["keep"] == [0, 1, 2, 4, 6]
