import csv
import json
from pathlib import Path

import pytest

from specsim.e002 import decode, run
from specsim.rounds import summarize_decode

CONFIG = Path("experiments/E002/cases.json")
TABLE = {"": "ax", "ab": "cd", "abcde": "fg", "axc": "de", "axcdef": "g"}


def by(log, name):
    return [e for e in log if e["event"] == name]


def sd(target, **kwargs):
    return decode(mode="SD", target=target, **({"limit": 7, "k": 2, "drafts": TABLE} | kwargs))


@pytest.mark.parametrize("target,chunks,times,calls,corrections,bonuses", [
    ("abcdefg", ["ab", "cde", "fg"], [6000, 12000, 18000], 6, 1, 1),
    ("axcdefg", ["axc", "def", "g"], [6000, 12000, 17000], 5, 0, 2),
])
def test_manual(target, chunks, times, calls, corrections, bonuses):
    events = sd(target)
    rows, request = summarize_decode(events)
    assert [(e["t_us"], "".join(e["tokens"])) for e in by(events, "commit")] == list(zip(times, chunks))
    assert [r["output"] for r in rows] == chunks
    assert request["accepted"] == 5
    assert request["draft_calls"] == request["drafted"] == calls
    assert request["verify_calls"] == 3
    assert request["draft_busy_us"] == calls * 1000
    assert request["verify_busy_us"] == 12000
    assert (request["corrections"], request["bonuses"]) == (corrections, bonuses)
    assert request["output"] == target
    assert request["drain_us"] == request["last_commit_us"] == times[-1]
    ar = decode(mode="AR", target=target, limit=7, drafts={}, k=2)
    assert [(e["t_us"], e["tokens"]) for e in by(ar, "commit")] == [
        (i * 4000, [t]) for i, t in enumerate(target, 1)]
    assert len(by(ar, "start")) == 7 and ar[-1]["t_us"] == 28000
    assert ar == sd(target, k=0, drafts={})


def test_divergence_only_after_first_verdict():
    left, right = sd("abcdefg"), sd("axcdefg")
    i = left.index(by(left, "verdict")[0])
    assert left[:i] == right[:i] == sd("a")[:i]
    assert [(e["t_us"], e["stage"]) for e in by(left[:i], "create")] == [
        (0, "D"), (1000, "D"), (2000, "V")]
    for log, prefix, token in [(left, "ab", "c"), (right, "axc", "d")]:
        created = by(log, "create")[3]
        assert (created["t_us"], created["prefix"], created["round_id"]) == (6000, prefix, 2)
        assert created["seq"] > by(log, "commit")[0]["seq"]
        assert created["candidates"] == []
        assert by(log, "pending")[2]["path"] == prefix + token
        assert by(log, "pending")[2]["t_us"] == 7000
        prior = None
        for work in by(log, "create"):
            assert work["deps"] == ([] if prior is None else [prior["work_id"]])
            if prior:
                assert work["seq"] > prior["seq"] and work["t_us"] == prior["t_us"]
            prior, = [e for e in by(log, "release") if e["work_id"] == work["work_id"]]


@pytest.mark.parametrize("target,table,k,limit,parts,stop,charges,reason", [
    ("abc", {"": "xy", "a": "bc"}, 2, 3, ["a", "bc"], "limit", (4, 2), "correction"),
    ("abcd", {"": "axq", "ab": "cd"}, 3, 4, ["ab", "cd"], "limit", (5, 2), "correction"),
    ("abcdef", {"": "ab", "abc": "de"}, 2, 6, ["abc", "def"], "limit", (4, 2), "bonus"),
    ("abc", {"": "a", "ab": "c"}, 1, 3, ["ab", "c"], "limit", (2, 2), "bonus"),
    ("abc", {"": "ab"}, 8, 2, ["ab"], "limit", (2, 1), "accepted"),
    ("abc", {"": "a"}, 2, 1, ["a"], "limit", (1, 1), "accepted"),
    ("a␃", {"": "a␃q"}, 3, 4, ["a␃"], "eos", (2, 1), "accepted"),
    ("a␃", {"": "ax"}, 2, 4, ["a␃"], "eos", (2, 1), "correction"),
    ("ab␃", {"": "ab"}, 2, 4, ["ab␃"], "eos", (2, 1), "bonus"),
    ("ab", {"": "␃", "a": "b"}, 3, 2, ["a", "b"], "limit", (2, 2), "correction"),
    ("a", {"": "ab"}, 2, 3, ["a"], "target_uncovered", (2, 1), "target_uncovered"),
    ("ab", {"": "ab"}, 2, 3, ["ab"], "target_uncovered", (2, 1), "target_uncovered"),
    ("abc", {"": "xy"}, 2, 3, ["a"], "draft_uncovered", (3, 1), "correction"),
    ("", {"": "x"}, 1, 1, [], "target_uncovered", (1, 1), "target_uncovered"),
    ("a", {"": "a"}, 2, 2, [], "draft_uncovered", (2, 0), None),
])
def test_edges(target, table, k, limit, parts, stop, charges, reason):
    events = sd(target, drafts=table, k=k, limit=limit)
    assert ["".join(e["tokens"]) for e in by(events, "commit")] == parts
    assert events[-1]["event"] == "stop" and events[-1]["reason"] == stop
    if reason:
        assert by(events, "verdict")[0]["reason"] == reason
    _, row = summarize_decode(events)
    assert (row["draft_calls"], row["verify_calls"]) == charges
    assert row["output_tokens"] == row["accepted"] + row["target_tokens"]
    assert row["output"] == target[:len(row["output"])]


def test_zero_limit_and_ar_short_tape():
    assert [e["event"] for e in sd("", limit=0, drafts={})] == ["request", "stop"]
    ar = decode(mode="AR", k=4, target="z", limit=4, drafts={})
    assert len(by(ar, "start")) == 2 and len(by(ar, "commit")) == 1
    assert ar[-1]["reason"] == "target_uncovered"


@pytest.mark.parametrize("kwargs", [{"k": -1}, {"k": True}, {"limit": 1.2}, {"limit": -1}])
def test_invalid_inputs(kwargs):
    with pytest.raises(ValueError):
        sd("abcdefg", **kwargs)


def test_formal_pairs_against_reference_and_repeat(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    run(CONFIG, first)
    run(CONFIG, second)
    for name in ("events.jsonl", "rounds.csv", "requests.csv"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    with pytest.raises(FileExistsError):
        run(CONFIG, first)
    data = json.loads(CONFIG.read_text())
    with (first / "requests.csv").open() as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 2 * len(data["cases"])
    for case in data["cases"]:
        for mode in ("AR", "SD"):
            row, = [r for r in rows if r["case_id"] == case["id"] + "-" + mode]
            tokens = list(case["private_target"][:case["limit"]])
            if "␃" in tokens:
                tokens = tokens[:tokens.index("␃") + 1]
            if mode == "SD" and case["id"] == "draft-gap":
                assert row["stop_reason"] == "draft_uncovered"
                tokens = ["a"]
            elif case["id"] in ("target-gap", "bonus-gap"):
                assert row["stop_reason"] == "target_uncovered"
            else:
                assert row["stop_reason"] == ("eos" if "␃" in tokens else "limit")
            assert list(row["output"]) == tokens
