"""Real execution observations. Probes never enter the comparison grid."""

import json
from pathlib import Path
import sys
from collections import defaultdict
from .generate import matrix
from specsim.online import simulate
from specsim.service_plan import normalize, plans
from specsim.service import observe


def tagged(doc):
    return list(plans(normalize(json.dumps(doc))))


def named(log, name):
    return [e for e in log if e["event"] == name]


def anchor(tag, log, calls):
    assert log[-1]["covered"]
    starts = named(log, "start")
    assert calls == [{k: e[k] for k in ("t_us", "work_id", "stage")} for e in starts]
    times = defaultdict(list)
    for event in named(log, "commit"):
        times[event["request_id"]].extend([event["t_us"]] * len(event["tokens"]))
    decisions = named(log, "decision")
    steps = named(log, "step")
    assert len(steps) == len(decisions)
    shapes = [e["execution"] for e in starts if e["stage"] == "V"]
    (summary,) = observe(log)["slo"]
    return dict(
        tag,
        actions=[d["a"] for d in decisions],
        steps=len(steps),
        times=dict(times),
        logical_rows=[s["L"] for s in shapes],
        physical_rows=[s["P"] for s in shapes],
        sync=[e["t_us"] for e in named(log, "sync")],
        jobs=len(calls),
        events=len(log),
        drain_us=log[-1]["t_us"],
        passed=summary["passed"],
        joint_passed=summary["joint_passed"],
    )


def scan(doc):
    for tag, args in tagged(doc):
        calls = []
        log = simulate(**args, registrations=calls)
        assert log == simulate(**args, reverse=True)
        yield anchor(tag, log, calls)


def probes():
    choices = {
        (t["flow"], t["objective"], t["policy"]): a
        for t, a in tagged(matrix())
        if t["rule"] == "deadline" and t["study"] in ("c1", "c2", "c3")
    }
    for p in ("trim", "efficiency", "ar_single"):
        for probe, f, g, u, v, expected in [
            ("first", "four", "four", "equal", "tight", "decision"),
            ("period", "resident", "resident", "relaxed", "strict", "decision"),
            ("target", "tree", "private", "tight", "tight", "target_read"),
            ("draft", "tree", "empty", "tight", "tight", "draft_read"),
        ]:
            if p == "ar_single" and probe == "draft":
                continue
            args = [choices[x, y, p] for x, y in ((f, u), (g, v))]
            logs = [simulate(**a) for a in args]

            def clean(e):
                return {k: v for k, v in e.items() if k not in ("case_id", "first_budget_us", "period_us")}

            # Quotations may change before actions, including for the first unchanged single request.
            def business(e):
                row = clean(e)
                if row["event"] == "decision":
                    row.pop("offers")
                return row

            diff = next(((a, b) for a, b in zip(*logs) if business(a) != business(b)), None)
            if diff is None:
                # AR commits A at 3 and starts its second token before the arrivals at 5.
                assert probe == "period" and p == "ar_single" and len(logs[0]) == len(logs[1])
                yield dict(probe=probe, policy=p, first=None)
                continue
            a, b = diff
            assert a["event"] == b["event"] == expected
            if expected == "decision":
                assert a["a"] != b["a"]
            else:
                assert named(logs[0], "decision")[0]["a"] == named(logs[1], "decision")[0]["a"]
                assert any(
                    e["event"] == "release" and e["work_id"] == a["work_id"]
                    for e in logs[0][: a["seq"] - 1]
                )
            yield dict(
                probe=probe,
                policy=p,
                first=a["event"],
                seq=a["seq"],
                t_us=a["t_us"],
                cases=[x["case_id"] for x in args],
                actions=[e.get("a") for e in (a, b)],
            )
        prefix = None
        for take in (4, 2 if p == "ar_single" else 1):
            args = choices["four", "tight", p]
            calls = []
            log = simulate(
                **dict(args, admission=lambda s: take if s.time == 0 else s.u), registrations=calls
            )
            d = named(log, "decision")[0]
            assert prefix is None or prefix == log[: d["seq"] - 1]
            prefix = log[: d["seq"] - 1]
            assert named(log, "start")[0]["members"] == list("ABCD"[:take])
            assert len(calls) == (1 if take == 4 else 2) * (1 if p == "ar_single" else 2)
            assert [e["t_us"] for e in named(log, "commit")] == (
                ([9] * 4 if p == "ar_single" else [11] * 4)
                if take == 4
                else ([5, 5, 10, 10] if p == "ar_single" else [5, 16, 16, 16])
            )
            yield dict(probe="force", policy=p, take=take, seq=d["seq"], events=log, registrations=calls)


if __name__ == "__main__":
    src = Path(__file__).with_name("cases.json")
    for name, rows in (("anchors", scan(json.loads(src.read_bytes()))), ("probes", probes())):
        with (Path(sys.argv[1]) / (name + ".jsonl")).open("x") as f:
            for row in rows:
                f.write(json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n")
