"""Independent window arithmetic and single-field corruptions of event streams."""

import pytest

from specsim.e003 import simulate
from specsim.windows import summarize_windows


def cross_window(d, v):
    # PRE accepts a from abcd. POST accepts b but corrects c to EOS.
    # d belongs to the first window, efgh to the second. All five lose
    # their ancestor, even though they have already released the device.
    text = "abcdefgh"
    return simulate(mode="PEARL", gamma=4, limit=8, target="ab␃",
                    drafts={text[:i]: char for i, char in enumerate(text)},
                    duration_us={"D": d, "V": v})


@pytest.mark.parametrize("d,v", [(2, 3), (2, 8), (2, 11)])
def test_cost_follows_producer_and_acceptance_follows_decision(d, v):
    events = cross_window(d, v)
    rows, total = summarize_windows(events)
    assert [(r["output"], r["accepted"], r["reused"], r["rejected"],
             r["corrections"], r["invalid_draft_us"]) for r in rows] == [
        ("a", 1, 0, 0, 0, d),
        ("b␃", 1, 1, 1, 1, 4 * d),
    ]
    assert total["output"] == "ab␃"
    assert (total["accepted"], total["reused"], total["rejected"],
            total["corrections"], total["invalid_draft_us"]) == (2, 1, 1, 1, 5 * d)

    for row, n, end in [(rows[0], 1, 1), (rows[1], 1, 2), (total, 2, 2)]:
        assert row["bonuses"] == row["invalid_tail_us"] == 0
        assert (row["draft_calls"], row["verify_calls"]) == (4 * n, n)
        assert row["draft_busy_us"] == n * 4 * d
        assert row["verify_busy_us"] == n * v
        assert row["overlap_us"] == n * min(4 * d, v)
        assert row["draft_wait_us"] == n * max(0, v - 4 * d)
        assert row["verify_wait_us"] == n * max(0, 4 * d - v)
        assert row["drain_us"] == row["last_commit_us"] == end * max(4 * d, v)


@pytest.mark.parametrize("field", ["reason", "path", "producer"])
def test_detect_single_inconsistent_field(field):
    events = cross_window(2, 3)
    _, total = summarize_windows(events)
    assert total["corrections"] == 1 and total["bonuses"] == 0
    verdict = [e for e in events if e["event"] == "verdict"][-1]
    compared = [e for e in events if e["event"] == "compare"][-1]["bindings"]
    assert [b["path"] for b in compared] == ["ab", "abc"]
    assert verdict["reason"] == "correction"
    if field == "reason":
        verdict["reason"] = "bonus"
    elif field == "path":
        compared[1]["path"] = "ab␃"
    else:
        compared[1]["producer"] = compared[0]["producer"]
    with pytest.raises(ValueError):
        summarize_windows(events)


def test_extra_after_full_sd_match_is_not_a_rejection():
    events = simulate(mode="SD", gamma=2, limit=3, target="abc", drafts={"": "a", "a": "b"},
                      duration_us={"D": 1, "V": 4})
    rows, total = summarize_windows(events)
    for row in (rows[0], total):
        assert (row["accepted"], row["rejected"], row["corrections"], row["bonuses"]) == (2, 0, 0, 1)
    verdict, = (e for e in events if e["event"] == "verdict")
    assert verdict["reason"] == "bonus"
    verdict["reason"] = "correction"
    with pytest.raises(ValueError):
        summarize_windows(events)
