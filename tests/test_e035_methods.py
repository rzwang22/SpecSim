import pytest

from specsim.e035 import simulate
from specsim.pool_stats import replay


@pytest.mark.parametrize("method,table,d,calls,visible,busy,drain", [
    ("ar", {}, 2, (0, 4), [], 0, 20),
    ("step", {"": "a", "a": "b", "ab": "c"}, 2, (3, 1), [2, 4, 6], 6, 11),
    ("block", {"": "abc"}, 2, (1, 1), [2, 2, 2], 2, 7),
    ("block", {"": "abc"}, 6, (1, 1), [6, 6, 6], 6, 11),
])
def test_c1(method, table, d, calls, visible, busy, drain):
    stream = simulate(method=method, table=table, target="abcd", limit=4, draft_us=d)
    works, nodes, rounds, total = replay(stream)
    assert (total["draft_calls"], total["verify_calls"]) == calls
    assert [n["published_us"] for n in nodes] == visible
    assert (total["draft_busy_us"], total["verify_busy_us"]) == (busy, calls[1] * 5)
    assert total["drain_us"] == drain and total["output"] == "abcd"
    assert total["accepted"] == len(visible) and len(works) == sum(calls)
    if visible:
        assert rounds[0]["reason"] == "bonus" and rounds[0]["extra"] == "d"


@pytest.mark.parametrize("prompt,result", [
    ("pq", ""), ("abXab", "X"), ("abXYab", "XY"), ("abXYZab", "XYZ"),
    ("abXabYZab", "YZ"), ("aaaaa", "a"), ("aaaa", ""), ("a", ""), ("", ""),
    ("abXYZWab", "XYZ"), ("abXabab", "Xab"),
])
def test_c2_lookup(prompt, result):
    stream = simulate(method="ngram", prompt=prompt, target=result + "q", limit=len(result) + 1)
    works, nodes, _, total = replay(stream)
    assert "".join(n["token"] for n in nodes) == result
    assert works[0]["result"] == ("hit" if result else "miss")
    assert total["drain_us"] == 7 and total["output"] == result + "q"


def test_c2_changes_after_ar():
    stream = simulate(method="ngram", prompt="abXYa", target="bXYq", limit=4)
    works, nodes, rounds, total = replay(stream)
    assert [w["result"] for w in works] == ["miss", "ar", "hit", "bonus"]
    assert [r["output"] for r in rounds] == ["b", "XYq"]
    assert [n["path"] for n in nodes] == ["bX", "bXY"]
    assert total["drain_us"] == 14 and total["accepted"] == 2


POOL = ["a", "ab", "abc", "ax", "axx"]


def tree(choice, target="abcd", pool=POOL):
    return simulate(method="tree", target=target, limit=4, budget=4, selection={"": choice},
                    table={"": pool, "ab": ["abc", "abcd"], "abc": ["abcd"], "axq": ["axqr"]})


@pytest.mark.parametrize("choice,outputs,rows,accepted", [
    (["a", "ab", "abc"], ["abcd"], [4], 3),
    (["a", "ax", "axx"], ["ab", "cd"], [4, 3], 3),
    (["a", "ab", "ax"], ["abc", "d"], [4, 2], 3),
])
def test_c3(choice, outputs, rows, accepted):
    _, nodes, rounds, total = replay(tree(choice))
    assert [r["output"] for r in rounds] == outputs
    assert [r["rows"] for r in rounds] == rows
    assert total["accepted"] == accepted and total["drain_us"] == 7 * len(rows)
    assert total["draft_calls"] == total["verify_calls"] == len(rows)
    if "axx" in choice:
        assert rounds[0]["reason"] == "correction" and rounds[0]["accepted"] == 1
        assert next(n["status"] for n in nodes if n["path"] == "ab") == "unselected"
        assert len({n["node_id"] for n in nodes if n["path"] == "abc"}) == 2


def test_c3_real_siblings_and_target_blindness():
    choice = ["a", "ab", "ax"]
    left = tree(choice)
    right = tree(choice, "axqr")
    assert replay(left) == replay(tree(choice, pool=list(reversed(POOL))))
    assert replay(right)[2][0]["output"] == "axq"
    assert replay(right)[2][0]["accepted"] == 2
    i = next(i for i, e in enumerate(left) if e["event"] == "target_read")
    assert left[:i] == right[:i]
