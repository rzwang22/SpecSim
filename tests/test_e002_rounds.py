"""Handwritten traces independent of the decode policy, verifier and latency code."""

import pytest

from specsim.rounds import summarize_decode


def trace(*rows):
    for seq, (t, n, work, event, data) in enumerate(rows, 1):
        stage = work[0] if work else None
        yield dict(case_id="trial", seq=seq, request_id="Q", t_us=t, round_id=n,
                   work_id=work, stage=stage, resource=stage, event=event, **data)


def job(n, work, created, start, end, prefix, *candidates):
    return [
        (created, n, work, "create", dict(prefix=prefix, candidates=list(candidates))),
        (start, n, work, "start", {}),
        (end, n, work, "complete", {}),
        (end, n, work, "release", {}),
    ]


REQUEST = (0, None, None, "request", dict(prefix=""))


def test_round_increments_absolute_times_and_charges():
    rows, total = summarize_decode(trace(
        REQUEST,
        *job(1, "D1", 0, 2, 5, ""),
        (5, 1, "D1", "pending", dict(path="x")),
        *job(1, "V1", 5, 5, 12, "", "x"),
        (12, 1, "V1", "verdict", dict(matched=[], extra="a", reason="correction")),
        (12, 1, "V1", "commit", dict(tokens=["a"], prefix="a")),
        (12, 1, "V1", "retire", dict(path="x")),
        *job(2, "D2", 12, 12, 16, "a"),
        (16, 2, "D2", "pending", dict(path="ab")),
        *job(2, "V2", 16, 16, 22, "a", "ab"),
        (22, 2, "V2", "verdict", dict(matched=["ab"], extra="c", reason="bonus")),
        (22, 2, "V2", "accept", dict(path="ab", token="b")),
        (22, 2, "V2", "commit", dict(tokens=["b", "c"], prefix="abc")),
        (22, 2, "V2", "retire", dict(path="ab")),
        (22, None, None, "stop", dict(prefix="abc", reason="limit")),
    ))
    assert [(r["round_id"], r["prefix"], r["created_us"], r["draft"], r["output"],
             r["draft_busy_us"], r["verify_busy_us"], r["last_commit_us"], r["drain_us"],
             r["corrections"], r["bonuses"], r["accepted"], r["stop_reason"])
            for r in rows] == [
        (1, "", 0, "x", "a", 3, 7, 12, 12, 1, 0, 0, None),
        (2, "a", 12, "b", "bc", 4, 6, 22, 22, 0, 1, 1, "limit")]
    expected = dict(case_id="trial", request_id="Q", draft_calls=2, verify_calls=2,
                    drafted=2, accepted=1, corrections=1, bonuses=1, ar_tokens=0,
                    target_tokens=2, output_tokens=3, output="abc", draft_busy_us=7,
                    verify_busy_us=13, last_commit_us=22, drain_us=22, stop_reason="limit")
    assert expected.items() <= total.items()


def test_zero_limit_is_no_round():
    rows, total = summarize_decode(trace(
        REQUEST, (0, None, None, "stop", dict(prefix="", reason="limit"))))
    assert rows == []
    assert total["output"] == "" and total["last_commit_us"] is None
    assert total["drain_us"] == total["draft_calls"] == total["verify_calls"] == 0


@pytest.mark.parametrize("stage,reason", [("D", "draft_uncovered"), ("V", "target_uncovered")])
def test_uncovered_call_is_busy_without_publication(stage, reason):
    rows, total = summarize_decode(trace(
        REQUEST, *job(1, stage, 0, 0, 9, ""),
        (9, None, None, "stop", dict(prefix="", reason=reason))))
    for record in (rows[0], total):
        assert record["draft_calls"] + record["verify_calls"] == 1
        assert record["draft_busy_us"] + record["verify_busy_us"] == 9
        assert record["drafted"] == record["target_tokens"] == record["output_tokens"] == 0
        assert record["drain_us"] == 9 and record["last_commit_us"] is None
        assert record["stop_reason"] == reason


def test_ar_eos_is_a_target_token():
    rows, total = summarize_decode(trace(
        REQUEST, *job(1, "V", 0, 0, 4, ""),
        (4, 1, "V", "verdict", dict(matched=[], extra="#", reason="ar")),
        (4, 1, "V", "commit", dict(prefix="#", tokens=["#"])),
        (4, None, None, "stop", dict(prefix="#", reason="eos"))))
    for record in (rows[0], total):
        assert record["ar_tokens"] == record["target_tokens"] == record["output_tokens"] == 1
        assert record["accepted"] == record["bonuses"] == record["corrections"] == 0
        assert record["stop_reason"] == "eos"
