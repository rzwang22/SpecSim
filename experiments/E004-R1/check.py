"""Independent checks on exported E004 data only. Run from the repository root."""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def read(folder, name, count):
    groups = defaultdict(list)
    with (folder / name).open(encoding="utf-8", newline="") as f:
        rows = csv.DictReader(f) if name.endswith(".csv") else map(json.loads, f)
        for row in rows:
            groups[row["case_id"]].append(row)
    assert sum(map(len, groups.values())) == count, name
    return groups


def check_case(config, specs, events, registrations, works, steps, requests, summary):
    by_kind = defaultdict(list)
    for i, e in enumerate(events, 1):
        assert e["seq"] == i
        by_kind[e["event"]].append(e)
    covered = not by_kind["gap"]
    assert events[-1]["event"] == "end" and events[-1]["covered"] is covered
    assert summary["covered"] == str(covered)
    assert len(requests) == int(summary["requests"]) == len(specs)
    assert len(steps) == int(summary["steps"]) == len(by_kind["step"])
    assert [r["request_id"] for r in requests] == [s["id"] for s in specs] == events[0]["order"]
    for spec, row in zip(specs, requests, strict=True):
        rid = spec["id"]
        target = spec["private_target"][:spec["limit"]]
        if "␃" in target:
            target = target[:target.index("␃") + 1]
        commits = [e for e in by_kind["commit"] if e["request_id"] == rid]
        output = "".join(t for e in commits for t in e["tokens"])
        assert output == row["output"] and target.startswith(output)
        assert row["first_commit_us"] == (str(commits[0]["t_us"]) if commits else "")
        if covered:
            assert output == target and (len(output) == spec["limit"] or output.endswith("␃"))
        for gap in by_kind["gap"]:
            if gap["request_id"] == rid:
                assert gap["confirmed"] == output and gap["reason"] == row["stop_reason"]
                assert gap["offset"] == int(row["gap_offset"]) == len(output)
    tokens = sum(len(r["output"]) for r in requests)
    drain = max((e["t_us"] for e in by_kind["release"]), default=0)
    assert drain == events[-1]["t_us"] == int(summary["drain_us"])
    assert tokens == int(summary["output_tokens"])
    rate = str(round(tokens * 1e6 / drain, 6)) if covered and drain else ""
    assert rate == summary["tokens_per_s"]

    starts = {e["work_id"]: e for e in by_kind["start"]}
    ends = {e["work_id"]: e["t_us"] for e in by_kind["release"]}
    assert len(starts) == len(ends) == len(works) == len(by_kind["start"]) == len(by_kind["release"])
    assert set(starts) == set(ends) == {w["work_id"] for w in works}
    assert sorted((e["work_id"], e["stage"], e["t_us"]) for e in registrations) == sorted(
        (wid, e["stage"], e["t_us"]) for wid, e in starts.items())
    busy, calls, rows = Counter(), Counter(), Counter()
    for w in works:
        wid = w["work_id"]
        e = starts[wid]
        stage, step = e["stage"], e["step"]
        assert stage == w["stage"] and step == int(w["step"])
        assert e["members"] == json.loads(w["members"])
        assert e["t_us"] == int(w["start_us"]) and ends[wid] == int(w["release_us"])
        duration = ends[wid] - e["t_us"]
        assert duration == config[stage.lower()] == e["duration_us"] == int(w["duration_us"])
        calls[stage] += 1
        busy[stage] += duration
        inputs = json.loads(w["inputs"])
        if stage in ("X", "Y"):
            assert inputs == e["source"]
            source = starts[inputs]
            assert source["stage"] == {"X": "D", "Y": "V"}[stage]
            assert source["members"] == e["members"] and ends[inputs] <= e["t_us"]
            assert inputs == steps[step - 1]["producer" if stage == "X" else "verification"]
        else:
            assert inputs == e["inputs"] and [i["request_id"] for i in inputs] == e["members"]
        if stage == "V":
            for member in inputs:
                count = 1 + len(member["selected"])
                assert count == member["rows"] <= member["budget"]
                rows[step] += count
            assert rows[step] == e["rows"] == int(w["rows"])
        else:
            assert w["rows"] == "" and "rows" not in e
    for stage in "DXVY":
        assert (calls[stage], busy[stage]) == (int(summary[stage + "_calls"]),
                                               int(summary[stage + "_busy_us"]))
    assert all(rows[i] == int(s["rows"]) and i == int(s["step"]) for i, s in enumerate(steps, 1))
    assert sum(rows.values()) == int(summary["rows"])


def main(folder):
    cfg = json.loads(Path("experiments/E004/cases.json").read_text(encoding="utf-8"))
    cases = {}
    for case in cfg["cases"]:
        for mode in case.get("modes", ("serial", "dual", "ar")):
            cases[case["id"] + "-" + mode] = cfg["defaults"] | case
            if mode == "dual" and case.get("both_orders"):
                cases[case["id"] + "-dual-reverse"] = cfg["defaults"] | case
    counts = {"events.jsonl": 5240, "registrations.jsonl": 502, "works.csv": 502,
              "steps.csv": 199, "requests.csv": 104, "summary.csv": 53}
    tables = [read(folder, name, size) for name, size in counts.items()]
    assert all(t.keys() <= cases.keys() for t in tables)
    events, _, _, _, requests, summaries = tables
    assert len(cases) == 53 and summaries.keys() == events.keys() == cases.keys()
    for key, config in cases.items():
        try:
            check_case(config, cfg["workloads"][config["workload"]],
                       *(t[key] for t in tables[:-1]), summaries[key][0])
        except AssertionError as exc:
            raise AssertionError(key) from exc
    gaps = [(k, e["request_id"], e["offset"]) for k in cases for e in events[k] if e["event"] == "gap"]
    assert sorted(gaps) == [("short_draft-dual", "R", 0), ("short_parallel-dual", "S", 0),
                            ("short_target-dual", "R", 1)]
    for key, drain, first in (("slow-serial", 48, 12), ("slow-dual", 36, 15)):
        assert int(summaries[key][0]["drain_us"]) == drain
        assert int(next(r for r in requests[key] if r["request_id"] == "R")["first_commit_us"]) == first
    print("Verified 53 trials, 50 complete, 3 gaps, 104 requests, 199 steps, 502 works, 5240 events")
    print("Slow draft serial/dual drain 48/36 us, R first commit 12/15 us")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable checks")
    main(Path(sys.argv[1]))
