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


def test_confirmed_context_and_later_invalidations():
    import json

    events = cross_window(2, 8)
    rows, total = summarize_windows(events)
    assert total["anchor_reuses"] == total["reused"] == 1
    # a was confirmed, b was still unresolved when the second forward began.
    assert json.loads(rows[1]["anchor_source"]) == ["r1.D1", 1, 1, 2]
    assert json.loads(rows[1]["sources"]) == [["r1.D2", 1, 2], ["r1.D3", 1, 2]]
    assert json.loads(rows[0]["invalid_sources"]) == [["r1.D4", 1, 2]]
    assert total["rejected_draft_us"] == rows[0]["rejected_draft_us"] == 2
    assert rows[1]["rejected_draft_us"] == 0
    assert total["draft_busy_us"] == 2 * 2 + total["rejected_draft_us"] + total["invalid_draft_us"]


@pytest.mark.parametrize("old_us", (2000, 3000, 5000))
def test_async_reuse_wait_is_separate_from_resource_contention(old_us):
    from specsim.parallel import micro

    for target in ("ab", "zx", "␃"):
        rows, total = summarize_windows(micro(target=target, old_us=old_us))
        assert total["rejected_draft_us"] == 0  # a was preloaded
        assert total["reuse_wait_us"] == (abs(old_us - 3000) if target == "ab" else 0)
        assert total["queue_us"] == (max(0, old_us - 3000) if target == "zx" else 0)
        assert rows[0]["reuse_wait_us"] == total["reuse_wait_us"]


def test_raw_replay_matches_every_csv_cell(tmp_path):
    import csv
    import json
    from itertools import groupby
    from pathlib import Path

    from specsim.e003 import run

    out = tmp_path / "out"
    run(Path("experiments/E003/cases.json"), out)
    with (out / "events.jsonl").open() as source:
        records = list(map(json.loads, source))
    with (out / "windows.csv").open() as source:
        windows = list(csv.DictReader(source))
    with (out / "requests.csv").open() as source:
        requests = list(csv.DictReader(source))

    def check(actual, expected):
        metadata = {"strategy", "gamma", "limit", "registration"}
        assert set(actual) - metadata == set(expected)
        for k, v in expected.items():
            assert actual[k] == ("" if v is None else str(v))

    used = 0
    for row, (name, group) in zip(requests, groupby(records, lambda e: e["case_id"]), strict=True):
        rows, total = summarize_windows(list(group))
        assert row["case_id"] == name
        check(row, total)
        for actual, expected in zip(windows[used:used + len(rows)], rows, strict=True):
            check(actual, expected)
        used += len(rows)
    assert used == len(windows)
    assert any(e["event"] == "staged" for e in records)
    assert any(src[1] < src[2] for row in windows for src in json.loads(row["invalid_sources"]))
