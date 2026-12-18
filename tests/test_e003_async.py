"""A2: check the physical schedule separately from publication and commitment."""

import pytest

from specsim.engine import Engine
from specsim.parallel import micro
from specsim.stats import summarize


@pytest.mark.parametrize("target", ["ab", "zx", "␃"])
@pytest.mark.parametrize("old_us", [2000, 3000, 5000])
def test_async_protocol(monkeypatch, old_us, target):
    registered = []
    execute = Engine.execute

    def observe(engine, key, duration):
        registered.append((engine.env.now, key))
        return execute(engine, key, duration)

    monkeypatch.setattr(Engine, "execute", observe)
    log = micro(target=target, old_us=old_us, reverse=False)
    first = [key for t, key in registered if t == 0]
    assert len(first) == len(set(first)) == 2
    registered.clear()
    assert micro(target=target, old_us=old_us, reverse=True) == log
    assert [key for t, key in registered if t == 0] == first[::-1]

    def rows(event, stage=None):
        return [e for e in log if e["event"] == event and (not stage or e["stage"] == stage)]

    def times(event, stage):
        return [e["t_us"] for e in rows(event, stage)]

    accepted, restart, eos = target == "ab", target == "zx", target == "␃"
    free = max(old_us, 3000)
    second_v = free + (1000 if restart else 0)
    last = 3000 if eos else second_v + 3000
    drain = max(last, old_us)
    assert times("create", "D") == times("ready", "D") == ([0, 3000] if restart else [0])
    assert [e["branch_id"] for e in rows("start", "D")] == (["a", "z"] if restart else ["a"])
    assert times("start", "D") == ([0, free] if restart else [0])
    assert times("release", "D") == ([old_us, free + 1000] if restart else [old_us])
    assert times("create", "V") == times("start", "V") == ([0] if eos else [0, second_v])
    assert times("release", "V") == ([3000] if eos else [3000, last])
    assert [(e["t_us"], "".join(e["tokens"])) for e in rows("commit")] == (
        [(3000, target[0])] if eos else [(3000, target[0]), (last, target[1])])
    stop, = rows("stop")
    assert (stop["t_us"], stop["prefix"], stop["reason"]) == (
        last, target, "eos" if eos else "limit")

    old = rows("start", "D")[0]["work_id"]
    assert [(e["work_id"], e["t_us"]) for e in rows("invalidate_work")] == (
        [] if accepted else [(old, 3000)])
    published = [(e["path"], e["t_us"]) for e in rows("pending") if e["work_id"] == old]
    assert published == ([("ab", old_us)] if accepted or old_us < 3000 else [])
    if published:
        assert [e["t_us"] for e in rows("retire") if e["path"] == "ab"] == (
            [last] if accepted else [3000])
        assert not rows("discard")
    else:
        discard, = rows("discard")
        assert (discard["work_id"], discard["t_us"]) == (old, old_us)

    total = summarize(log)
    assert total["outputs"] == {"R": target} and total["pending"] == {"R": []}
    assert total["accepted"] == (2 if accepted else int(restart))
    assert (total["last_commit_us"], total["drain_us"]) == (last, drain)
    assert total["draft_busy_us"] == old_us + (1000 if restart else 0)
    assert total["verify_busy_us"] == (3000 if eos else 6000)
    assert total["overlap_us"] == min(old_us, 3000)
    assert total["invalid_draft_us"] == (0 if accepted else old_us)
    assert total["invalid_tail_us"] == (0 if accepted else max(0, old_us - 3000))
