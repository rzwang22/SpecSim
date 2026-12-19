"""Short block diagnostics do not publish, commit or charge for a partial draft."""
import pytest

from e004_r1_probe import block, find, pair
from specsim.batch_stats import replay
from specsim.batches import simulate
from specsim.engine import Engine


@pytest.mark.parametrize("spec,root,depth,provided,end", [
    (block({}), "", 3, 0, 2),
    (block({"": "ab"}), "", 3, 2, 2),
    (block({"": "ab"}, depth=2), "abc", 2, 0, 9),
    (block({"": "ab", "abc": "d"}, depth=2), "abc", 2, 1, 9),
    (block({"": "abc", "abcd": "e"}, limit=6, target="abcdef"), "abcd", 2, 1, 9),
])
def test_atomic_block_gap(spec, root, depth, provided, end):
    events = simulate([spec])
    _, _, (row,), total = replay(events)
    gap = find(events, "gap", reason="draft_uncovered", request_id="T")
    read = find(events, "draft_read", work_id=gap["work_id"])
    assert (read["snapshot"]["prefix"], read["snapshot"]["depth"]) == (root, depth)
    assert gap["offset"] == row["gap_offset"] == len(root) + provided
    assert read.get("provided", 0) == provided and read["nodes"] == []
    assert gap["confirmed"] == row["output"] == root
    assert not any(e["event"] in ("pending", "prepared") and e["work_id"] == gap["work_id"]
                   for e in events)
    assert [e["prefix"] for e in events if e["event"] == "commit"] == ([root] if root else [])
    assert (total["D_calls"], total["V_calls"]) == ((2, 1) if root else (1, 0))
    assert gap["t_us"] == total["drain_us"] == end
    assert not total["covered"] and total["tokens_per_s"] is None


def test_block_lookup_once_after_release(monkeypatch):
    seen = []
    original = Engine.emit

    def observe(engine, event, *args, **kwargs):
        if event == "release":
            seen.append((event, engine.env.now))
        original(engine, event, *args, **kwargs)

    class Tape(dict):
        def get(self, root, default=None):
            seen.append(("lookup", root))
            return super().get(root, default)

    monkeypatch.setattr(Engine, "emit", observe)
    simulate([block(Tape({"": "ab", "abc": "d"}), depth=2)])
    assert seen == [("release", 2), ("lookup", ""), ("release", 7), ("release", 9), ("lookup", "abc")]


@pytest.mark.parametrize("text,limit,target,reason", [
    ("abc", 3, "abc", "limit"), ("ab", 2, "ab", "limit"), ("a␃", 4, "a␃", "eos"),
])
def test_complete_clipped_or_eos_block(text, limit, target, reason):
    events = simulate([block({"": text}, limit=limit, target=target)])
    _, _, (row,), total = replay(events)
    assert (row["output"], row["stop_reason"], row["gap_offset"]) == (target, reason, None)
    assert total["covered"] and total["drain_us"] == 7
    assert "provided" not in find(events, "draft_read")


@pytest.mark.parametrize("mode,d,v,gap_at,end", [
    ("single", 2, 5, 2, 2), ("dual", 2, 5, 5, 9), ("dual", 7, 3, 15, 15),
])
def test_partial_member_preserves_actual_work(mode, d, v, gap_at, end):
    events = simulate([pair()[0], block({"": "a"})], mode=mode, m=2, d=d, v=v, x=1, y=1)
    calls, _, (p, t), total = replay(events)
    assert find(events, "gap", request_id="T")["t_us"] == gap_at
    assert t["output"] == "" and t["stop_reason"] == "draft_uncovered"
    assert not total["covered"] and total["drain_us"] == end and total["tokens_per_s"] is None
    assert len(calls) == sum(e["event"] == "release" for e in events)
    if mode == "single":
        assert len(calls) == 1 and p["output"] == ""
        assert find(events, "discard", request_id="P")["t_us"] == end
    else:
        assert [total[s + "_busy_us"] for s in "DVXY"] == [2 * d, v, 1, 1]
        assert [(e["request_id"], e["t_us"]) for e in events if e["event"] == "commit"] == [("P", end)]
    assert t["gap_offset"] == 1


def test_target_gap_and_ngram_miss():
    events = simulate([block({"": "abc"}, target="a")])
    _, _, (row,), total = replay(events)
    assert find(events, "gap", reason="target_uncovered")["offset"] == row["gap_offset"] == 1
    assert row["output"] == "a" and not total["covered"]
    events = simulate([pair()[0] | dict(method="ngram")])
    _, _, (row,), total = replay(events)
    assert find(events, "draft_read")["status"] == "miss"
    assert row["output"] == "p" and row["gap_offset"] is None
    assert total["covered"] and total["rows"] == 1


@pytest.mark.parametrize("field,value", [
    ("offset", 0), ("confirmed", "a"), ("depth", 3), ("remove", None),
    ("provided", 0), ("provided", True), ("provided", 1.0),
    ("consistent", 2), ("consistent", -1),
])
def test_reject_contradictory_gap(field, value):
    events = simulate([block({"": "a"}, limit=2)])
    read, gap = find(events, "draft_read"), find(events, "gap")
    # Start from the correct pair even when exercising the old reader.
    read["provided"] = gap["offset"] = 1
    if field == "remove":
        del read["provided"]
    elif field == "consistent":  # Even a matching offset cannot rescue an impossible length.
        read["provided"] = gap["offset"] = value
    elif field == "depth":
        read["snapshot"]["depth"] = find(events, "start")["inputs"][0]["depth"] = value
    elif field == "provided":
        read[field] = value
    else:
        gap[field] = value
    with pytest.raises(ValueError):
        replay(events)


def test_no_partial_count_on_success():
    events = simulate([block({"": "ab"}, limit=2)])
    find(events, "draft_read")["provided"] = 1
    with pytest.raises(ValueError):
        replay(events)
