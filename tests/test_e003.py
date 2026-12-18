"""Fig.3, physical access boundaries, and complete synthetic experiments."""

import csv
import json
from pathlib import Path

import pytest

from specsim.e003 import run, simulate
from specsim.engine import Engine
from specsim.windows import summarize_windows


CONFIG = Path("experiments/E003/cases.json")
DATA = json.loads(CONFIG.read_text())


def trial(name, mode="PEARL", reverse=False):
    case, = [c for c in DATA["cases"] if c["id"] == name]
    return simulate(mode=mode, gamma=case["gamma"], limit=case["limit"],
                    target=case["private_target"], drafts=DATA["draft_tables"][case["table"]],
                    duration_us=case.get("duration_us", DATA["duration_us"]), reverse=reverse)


def by(events, kind, stage=None):
    return [e for e in events if e["event"] == kind and (stage is None or e["stage"] == stage)]


def compared(events):
    return ["".join(b["path"][-1] for b in e["bindings"]) for e in by(events, "compare")]


def test_four_windows_and_restart():
    events = trial("figure")
    assert trial("figure", reverse=True) == events
    assert [e["context"] for e in by(events, "start", "V")] == [
        "", "X", "Xdef", "Xdefghi", "XdefghY"]
    assert [e["mode"] for e in by(events, "start", "V")] == ["PRE", "PRE", "POST", "POST", "PRE"]
    assert compared(events) == ["a", "d", "efg", "hi", "m"]
    assert [e["path"][-1] for e in by(events, "accept")] == list("defgh")
    assert [e["path"][-1] for e in by(events, "retain")] == list("efhi")
    assert [e["t_us"] for e in by(events, "commit")] == [3000, 6000, 9000, 12000, 15000]
    assert [e["prefix"] for e in by(events, "commit")] == [
        "X", "Xd", "Xdefg", "XdefghY", "XdefghY␃"]
    assert "".join(e["path"][-1] for e in by(events, "result", "D")) == "abcdefghijklmno"
    assert not any(e["path"][-1] in "clo" for e in by(events, "pending"))
    windows, totals = summarize_windows(events)
    assert [w["output"] for w in windows] == ["X", "d", "efg", "hY", "␃"]
    for n in (4, 5):
        for field, expected in dict(accepted=5, corrections=n-2, bonuses=0,
                                    draft_calls=n*3, verify_calls=n, draft_busy_us=n*3000,
                                    verify_busy_us=n*3000, overlap_us=n*3000,
                                    invalid_draft_us=5000 if n == 4 else 7000).items():
            assert sum(w[field] for w in windows[:n]) == expected
            if n == 5:
                assert totals[field] == expected
        assert windows[n-1]["drain_us"] == n*3000


@pytest.mark.parametrize("variant", ("one-change", "short-change"))
def test_first_difference_is_third_verdict(variant):
    orig, changed = trial("figure"), trial(variant)
    pivot = orig.index(by(orig, "verdict")[2])
    assert orig[:pivot] == changed[:pivot]
    assert changed[pivot]["reason"] == "correction" and changed[pivot]["extra"] == "Z"
    assert "".join(by(changed, "commit")[2]["tokens"]) == "efZ"
    assert [e["mode"] for e in by(changed, "start", "V")][3] == "PRE"
    assert by(changed, "start", "D")[9]["branch_id"] == "XdefZ"
    assert len([e for e in by(changed, "invalidate_work") if e["t_us"] == 9000]) == 2


@pytest.mark.parametrize("case,checks,ends,waits", [
    ("unit", ["a", "b", "c", "d"], [3000, 6000, 9000, 12000], (8000, 0)),
    ("draft-first", ["a", "bc", "de", "fg"], [3000, 6000, 9000, 12000], (5000, 0)),
    ("target-first", ["a", "bcd", "efg", "h"], [6000, 12000, 16000, 17000], (0, 13000)),
    ("verify-tail", ["a", "bc"], [5000, 10000], (2000, 0)),
])
def test_barriers(case, checks, ends, waits):
    events = trial(case)
    assert compared(events) == checks
    assert [e["t_us"] for e in by(events, "verdict")] == ends
    _, row = summarize_windows(events)
    assert (row["draft_wait_us"], row["verify_wait_us"]) == waits
    for n, end in enumerate(ends, 1):
        releases = by([e for e in events if e["round_id"] == n], "release")
        assert max(e["t_us"] for e in releases) == end


def test_reads_require_both_physical_results(monkeypatch):
    engines, reads, drafts = [], [], []
    original = Engine.run

    def observe(engine):
        assert not engine.jobs
        engines.append(engine)
        return original(engine)

    class Private(str):
        def __len__(self):
            pytest.fail("private length")
        def __getitem__(self, key):
            assert isinstance(key, slice) and key.stop == key.start + 1
            engine, = engines
            assert not engine.occupied
            reads.append((engine.env.now, key.start))
            return super().__getitem__(key)

    class Table(dict):
        def get(self, key, default):
            engine, = engines
            drafts.append((engine.env.now, key, len(engine.jobs)))
            return super().get(key, default)

    monkeypatch.setattr(Engine, "run", observe)
    simulate(mode="PEARL", target=Private("a␃later"), drafts=Table(DATA["draft_tables"]["chain"]),
             gamma=3, limit=6, duration_us={"D": 2, "V": 1})
    assert reads == [(6, 0), (12, 1)]
    assert drafts == [(2, "", 2), (4, "a", 3), (6, "ab", 4),
                      (8, "abc", 6), (10, "abcd", 7), (12, "abcde", 8)]


@pytest.mark.parametrize("v", (1, 4, 8))
def test_missing_draft_waits_for_started_forward(v):
    events = simulate(mode="PEARL", gamma=3, limit=4, target="abcd", drafts={"": "a"},
                      duration_us={"D": 2, "V": v})
    assert not by(events, "commit") and not by(events, "verdict")
    assert len(by(events, "release")) == 3
    assert events[-1]["reason"] == "draft_uncovered"
    assert events[-1]["t_us"] == max(v, 4)


@pytest.mark.parametrize("width", (0, -1, True, 1.5))
def test_invalid_gamma(width):
    with pytest.raises(ValueError):
        simulate(mode="PEARL", gamma=width, limit=3, target="abc", drafts={})


def test_stable_files_and_independent_reference(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    run(CONFIG, first)
    run(CONFIG, second)
    with pytest.raises(FileExistsError):
        run(CONFIG, first)
    for name in ("events.jsonl", "windows.csv", "requests.csv"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    with (first / "requests.csv").open() as source:
        results = {row["case_id"]: row for row in csv.DictReader(source)}
    assert len(results) == 18 + 3 * len(DATA["cases"])
    for case in DATA["cases"]:
        reference = case["private_target"][:case["limit"]]
        if "␃" in reference:
            reference = reference[:reference.index("␃") + 1]
        for mode in ("AR", "SD", "PEARL"):
            row = results[case["id"] + "-" + mode]
            if case["id"] == "draft-gap" and mode != "AR":
                assert row["stop_reason"] == "draft_uncovered" and not row["output"]
            else:
                assert row["output"] == reference
                end = "eos" if reference.endswith("␃") else "limit"
                assert row["stop_reason"] == ("target_uncovered" if case["id"] == "target-gap" else end)


@pytest.mark.parametrize("width,target", [(1, ""), (3, "ab")])
def test_gap_cannot_expose_an_unpublished_candidate(monkeypatch, width, target):
    from specsim.parallel import WindowPolicy

    original = WindowPolicy.__call__
    observations = []

    def capture(policy, view):
        observations.append(view)
        return original(policy, view)

    monkeypatch.setattr(WindowPolicy, "__call__", capture)
    events = simulate(mode="PEARL", gamma=width, target=target, limit=6,
                      drafts=DATA["draft_tables"]["chain"],
                      duration_us={"D": 1, "V": width})
    assert events[-1]["reason"] == "target_uncovered"
    assert not observations[-1].candidates
    assert all(e["round_id"] and e["work_id"] for e in by(events, "retire"))
    assert not [e for e in by(events, "pending") if e["t_us"] == events[-1]["t_us"]]
