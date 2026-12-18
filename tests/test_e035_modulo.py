"""End-to-end tests for a new source after the four-method freeze."""
from itertools import product
import json

import pytest

from specsim.e035 import simulate
from specsim.pool_stats import replay


def test_switch_shape_from_actual_commits():
    events = simulate(method="modulo", target="axbcbcd", limit=7)
    works, nodes, rounds, total = replay(json.loads(json.dumps(events)))
    assert [len(e["nodes"]) for e in events if e["event"] == "draft_read"] == [1, 0, 1, 2]
    assert [n["path"] for n in nodes] == ["a", "axba", "axbcb", "axbcbc"]
    assert [r["prefix"] for r in rounds] == ["", "ax", "axb", "axbc"]
    assert [r["output"] for r in rounds] == ["ax", "b", "c", "bcd"]
    assert [r["rows"] for r in rounds] == [2, 1, 2, 3]
    assert [w["result"] for w in works] == [
        "hit", "bonus", "miss", "ar", "hit", "correction", "hit", "bonus"]
    assert total["accepted"] == 3 and total["misses"] == 1
    assert (total["draft_busy_us"], total["verify_busy_us"], total["drain_us"]) == (8, 20, 28)


@pytest.mark.parametrize("limit", range(5))
def test_modulo_against_position_oracle(limit):
    for length in range(4):
        for tokens in product("abc␃", repeat=length):
            target = "".join(tokens)
            expected = target[:limit]
            stop = "limit" if len(expected) == limit else "target_uncovered"
            if "␃" in expected:
                expected = expected[:expected.index("␃") + 1]
                stop = "eos"
            events = simulate(method="modulo", target=target, limit=limit)
            assert "".join(t for e in events if e["event"] == "commit"
                           for t in e["tokens"]) == expected
            assert events[-1]["reason"] == stop
            summary = replay(events)[-1]
            assert (summary["output"], summary["stop_reason"]) == (expected, stop)
