"""C1 contract tests. The optional physical tensor probe uses a separate locked environment."""

import pytest


def test_past_gap_and_safety_row():
    from experiments.E025.model import query

    p, q, rows = query([[10, 11, 12], [31, 32]], [[[21], [22], [22, 24]], [[41]]], [2, 0])
    assert (p, q) == (2, 4)
    assert rows == [
        dict(
            ids=[12, 21, 22, 24],
            pos=[2, 3, 3, 4],
            see=[[0, 1, 2], [0, 1, 2, 3], [0, 1, 2, 4], [0, 1, 2, 4, 5]],
            rows=[0, 1, 2, 3],
        ),
        dict(ids=[31, 32, 41, 0], pos=[0, 1, 2, 0], see=[[2], [2, 3], [2, 3, 4], [5]], rows=[1, 2]),
    ]


def test_mixed_depth_and_unequal_past():
    from experiments.E025.model import query

    trees = [[[7], [8], [8, 9], [7, 9]], []]
    p, q, rows = query([[4, 5], [1, 2, 3, 4, 5, 6]], trees, [1, 5])
    assert (p, q) == (5, 5)
    assert rows[0]["see"][-2:] == [[0, 5, 7, 8], [0, 5, 6, 9]]
    assert rows[0]["pos"] == [1, 2, 2, 3, 3]
    assert rows[1]["pos"] == [5, 0, 0, 0, 0]
    assert rows[1]["see"] == [[0, 1, 2, 3, 4, 5], [6], [7], [8], [9]]


@pytest.mark.parametrize("c", [-1, 1, 3, 4, False, 2.0, None])
def test_cache_cannot_cover_live_root_or_skip(c):
    from experiments.E025.model import query

    with pytest.raises(ValueError):
        query([[1, 2, 3]], [[]], [c])


@pytest.mark.parametrize("tree", [[[1], [1]], [[1, 2], [1]], [[0], [0, 2]], [[False]], [[50277]]])
def test_bad_tree_never_reaches_model(tree):
    from experiments.E025.model import query

    with pytest.raises(ValueError):
        query([[3, 4]], [tree], [1])


@pytest.mark.parametrize(
    "paths,pred,limit,out,visit,kept",
    [
        ([], [22], 1, [22], [0], [0, 1, 5]),
        ([[21], [22]], [22, 8, 31], 2, [22, 31], [0, 2], [0, 1, 5, 7]),
        ([[22], [21]], [22, 31, 8], 2, [22, 31], [0, 1], [0, 1, 5, 6]),
        ([[21], [22]], [23, 8, 31], 2, [23], [0], [0, 1, 5]),
        ([[21], [22]], [22, 8, 31], 1, [22], [0], [0, 1, 5]),
        ([[0], [22]], [0, 8, 31], 2, [0], [0], [0, 1, 5]),
        ([[21], [22]], [22, 8, 0], 2, [22, 0], [0, 2], [0, 1, 5, 7]),
        ([[21], [22], [22, 24]], [22, 8, 24, 31], 3, [22, 24, 31], [0, 2, 3], [0, 1, 5, 7, 8]),
    ],
)
def test_keep_only_visited_producers(paths, pred, limit, out, visit, kept):
    from experiments.E025.model import columns, verdict

    assert verdict(paths, pred, limit) == (out, visit)
    assert columns(3, 2, 5, visit) == kept


@pytest.mark.parametrize("pred,remain", [([22], 1), ([22, 50277], 1), ([False, 3], 1), ([22, 3], 0)])
def test_bad_predictions_abort(pred, remain):
    from experiments.E025.model import verdict

    with pytest.raises(ValueError):
        verdict([[22]], pred, remain)


@pytest.mark.parametrize("field", ["uid", "owner", "step", "version", "prefix"])
def test_reuse_requires_instance_and_producer(field):
    from experiments.E025.model import Stored

    args = dict(uid=(1, "run", 4), owner="1111A", step=2, version=2, prefix=(10, 11, 12))
    state = Stored(**args, layers=())
    state.require(**args)
    args[field] = dict(uid=(1, "run", 5), owner="1111C", step=1, version=1, prefix=(10, 11, 13))[field]
    with pytest.raises(ValueError):
        state.require(**args)


@pytest.mark.parametrize(
    "flip,margin,error,trigger",
    [(0, 0.01, 0.0009, False), (1, 0.01, 0, True), (0, 0.001, 0, True), (0, 0.01, 0.001, True)],
)
def test_precision_alert(flip, margin, error, trigger):
    from experiments.E025.diagnose import alert

    t = [[2, 0.0, 3, -0.1], [2 + flip, 0.0, 4, -margin], [2, 0.0, 3, -0.1]]
    d = [[1, 0.0, 0.0], [1, 0.0, 0.0], [1, -error, 0.0]]
    assert alert(dict(top=t, delta=d)) is trigger
