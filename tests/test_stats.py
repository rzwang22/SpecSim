import pytest

from specsim.stats import overlap_us, summarize


def test_overlap_unions_ignore_duplicates_and_touching_endpoints():
    draft = [(8, 11), (1, 5), (3, 6), (2, 4), (8, 11)]
    verify = [(4, 9), (2, 5), (11, 12)]
    # [1,6) ∪ [8,11) meets [2,9) ∪ [11,12) in [2,6) ∪ [8,9).
    assert overlap_us(draft, verify) == overlap_us(verify, draft) == 5
    assert overlap_us([(1, 2)], [(2, 3)]) == overlap_us([], verify) == 0


def log(*rows):
    for seq, (t, event, details) in enumerate(rows, start=1):
        yield dict(case_id="unit", seq=seq, t_us=t, event=event, request_id="X",
                   stage=None, work_id=None, resource=None) | details


def test_device_work_accumulates_but_overlap_counts_time_once():
    left = dict(work_id="l", stage="D", resource="left")
    right = dict(work_id="r", stage="D", resource="right")
    target = dict(work_id="v", stage="V", resource="target")
    events = log(
        (0, "request", {}), (0, "start", left), (1, "start", target),
        (2, "start", right), (3, "complete", left), (3, "release", left),
        (4, "complete", target), (4, "release", target),
        (4, "invalidate_work", left), (4, "invalidate_work", right),
        (4, "commit", dict(tokens=["q"], prefix="q")),
        (7, "complete", right), (7, "release", right),
    )
    row = summarize(events)
    assert row["case_id"] == "unit"
    assert row["draft_busy_us"] == row["invalid_draft_us"] == 8
    assert row["overlap_us"] == row["invalid_tail_us"] == 3
    assert row["busy_by_resource_us"] == {"left": 3, "right": 5, "target": 3}
    assert row["budget_rows"] is None
    assert (row["last_commit_us"], row["drain_us"]) == (4, 7)


def test_pending_rebases_after_multiple_commits():
    row = summarize(log(
        (0, "request", {}), (0, "pending", dict(path="a")),
        (0, "pending", dict(path="ab")), (0, "pending", dict(path="abz")),
        (0, "pending", dict(path="abc")), (1, "retire", dict(path="a")),
        (1, "commit", dict(tokens=["a"], prefix="a")),
        (2, "retire", dict(path="ab")), (2, "commit", dict(tokens=["b"], prefix="ab")),
    ))
    assert row["outputs"] == {"X": "ab"}
    assert row["pending"] == {"X": ["c", "z"]}
    assert row["output_tokens"] == 2
    assert row["last_commit_us"] == 2


def test_no_verdict_yet():
    row = summarize(log((0, "request", {}), (0, "pending", dict(path="x"))))
    assert row["last_commit_us"] is None
    assert row["drain_us"] == row["verify_calls"] == row["output_tokens"] == 0
    assert row["pending"] == {"X": ["x"]}


def test_detect_unreleased_work():
    item = dict(work_id="l", stage="D", resource="left")
    with pytest.raises(ValueError, match="release"):
        summarize(log((0, "request", {}), (0, "start", item), (2, "complete", item)))


def test_detect_prefix_rewrite():
    with pytest.raises(ValueError, match="prefix"):
        summarize(log(
            (0, "request", {}), (1, "commit", dict(tokens=["a"], prefix="a")),
            (2, "commit", dict(tokens=["b"], prefix="xb")),
        ))
