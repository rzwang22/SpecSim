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


def test_accesses_follow_physical_completion_with_one_live_job(monkeypatch):
    """Observe actual accesses and registrations, independently of exported tags."""
    from specsim.engine import Engine

    engines, reads, calls = [], [], []
    original = Engine.run

    def observe(engine):
        engines.append(engine)
        assert not engine.jobs
        return original(engine)

    def note(kind, index):
        engine = engines[-1]
        assert not engine.occupied
        assert engine.jobs.keys() == engine.completed
        reads.append((kind, engine.env.now, index, len(engine.jobs)))

    class Tape(str):
        def __len__(self):
            pytest.fail("target length inspected")

        def __getitem__(self, key):
            assert isinstance(key, slice) and key.stop - key.start == 1
            note("target", key.start)
            return super().__getitem__(key)

    class Table(dict):
        def get(self, prefix, default):
            note("draft", prefix)
            return super().get(prefix, default)

    def register(env, generator):
        engine = engines[-1]
        assert env == engine.env
        assert len(engine.jobs.keys() - engine.completed) == 1
        calls.append(env.now)
        return old_process(env, generator)

    import simpy
    old_process = simpy.Environment.process
    monkeypatch.setattr(Engine, "run", observe)
    monkeypatch.setattr(simpy.Environment, "process", register)
    events = sd(Tape("ab␃never"), drafts=Table({"": "xy", "a": "b␃"}),
                limit=8, duration_us={"D": 3, "V": 7})
    assert events[-1]["prefix"] == "ab␃"
    assert len(engines) == 1
    assert calls == [0, 3, 6, 13, 16, 19]
    assert reads == [
        ("draft", 3, "", 1), ("draft", 6, "", 2), ("target", 13, 0, 3),
        ("draft", 16, "a", 4), ("draft", 19, "a", 5),
        ("target", 26, 1, 6), ("target", 26, 2, 6),
    ]
    reads.clear()
    decode(mode="AR", target=Tape("a␃never"), drafts=Table({}), k=5, limit=8)
    assert reads == [("target", 4000, 0, 1), ("target", 8000, 1, 2)]
    assert len(engines) == 2 and engines[0].env is not engines[1].env


def test_independent_event_accounting(tmp_path):
    """Check exported files using only the published events and public costs."""
    out = tmp_path / "audit"
    run(CONFIG, out)
    data = json.loads(CONFIG.read_text())
    streams = {}
    for line in (out / "events.jsonl").read_text().splitlines():
        event = json.loads(line)
        streams.setdefault(event["case_id"], []).append(event)
    with (out / "rounds.csv").open() as source:
        rounds = list(csv.DictReader(source))
    with (out / "requests.csv").open() as source:
        requests = list(csv.DictReader(source))
    assert len(requests) == len(streams)
    for row in requests:
        log = streams[row["case_id"]]
        times = [e["t_us"] for e in log]
        assert times == sorted(times)
        assert [e["seq"] for e in log] == list(range(1, len(log) + 1))
        assert [e["event"] for e in log if e["round_id"] is None] == ["request", "stop"]
        created = by(log, "create")
        for action in ("ready", "start", "complete", "release"):
            assert [e["work_id"] for e in by(log, action)] == [e["work_id"] for e in created]
        clock = 0
        busy = {"D": 0, "V": 0}
        for job, start, end in zip(created, by(log, "start"), by(log, "release"), strict=True):
            assert job["t_us"] == start["t_us"] == clock
            cost = data["duration_us"][job["stage"]]
            clock += cost
            busy[job["stage"]] += cost
            assert end["t_us"] == clock
        assert clock == int(row["drain_us"]) == log[-1]["t_us"]
        assert busy == {"D": int(row["draft_busy_us"]), "V": int(row["verify_busy_us"])}
        prefix = ""
        rows = [r for r in rounds if r["case_id"] == row["case_id"]]
        assert len(rows) == len({e["round_id"] for e in created})
        for number, r in enumerate(rows, 1):
            step = [e for e in log if e["round_id"] == number]
            assert int(r["round_id"]) == number and r["prefix"] == prefix
            assert step[0]["event"] == "create" and step[0]["t_us"] == int(r["created_us"])
            assert all(e["prefix"] == prefix for e in by(step, "create"))
            draft = "".join(e["path"][-1] for e in by(step, "pending"))
            output = "".join(t for e in by(step, "commit") for t in e["tokens"])
            assert r["draft"] == draft and r["output"] == output
            assert r["stop_reason"] or output
            # Derive the accepted length without consulting accept or verdict.
            common = 0
            for d, t in zip(draft, output):
                if d != t:
                    break
                common += 1
            assert int(r["accepted"]) == common == len(by(step, "accept"))
            extra = len(output) - common
            assert extra in (0, 1) and int(r["target_tokens"]) == extra
            assert int(r["corrections"]) == int(extra and common < len(draft))
            assert int(r["bonuses"]) == int(extra and 0 < common == len(draft))
            assert int(r["ar_tokens"]) == int(extra and not draft)
            prefix += output
        assert prefix == row["output"] == log[-1]["prefix"]
