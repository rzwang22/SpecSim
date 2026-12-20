"""Forced public actions for validating small offline histories against the real engine."""

import contextlib
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path.cwd()))
from experiments.E007.check_analysis import check
from experiments.E007.contrast import contrast
from experiments.E007.hindsight import enumerate_paths
from specsim.batches import simulate
from specsim.e007 import run
from specsim.selection import highest

INPUT = Path("experiments/E008/a0.json")
OLD = Path("results/E008/a0-legacy.jsonl")


def execute(case, model, actions=None, sink=None):
    choices = iter(actions or ())

    def forced(view):
        ends = {o.request_id: len(o.root) + o.remaining for o in view.offers}
        kept = [p for p in highest(view) if len(p.option.node.path) < ends[p.option.node.request_id]]
        k = next(choices)
        if k > len(kept):
            raise ValueError("invalid forced action")
        return kept[:k]

    events = simulate(
        case["requests"],
        m=case["m"],
        selector="efficiency" if actions is None else forced,
        batch_budget=case["budgets"][0],
        v={k: v for k, v in model.items() if k != "id"},
        d=case.get("d", 2),
        x=case.get("x", 0),
        y=case.get("y", 0),
        events=sink,
    )
    ks = [len(e["picks"]) for e in events if e["event"] == "select"]
    fees = [
        sum(e["duration_us"] for e in events if e["event"] == "start" and e["step"] == i + 1)
        for i in range(len(ks))
    ]
    return dict(
        ks=ks,
        fees=fees,
        drain_us=events[-1]["t_us"],
        outputs={e["request_id"]: e["prefix"] for e in events if e["event"] == "stop"},
    )


def original():
    cases = json.loads(Path("experiments/E007/cases.json").read_bytes())["cases"]
    for h in map(json.loads, Path("results/E007/hindsight.jsonl").read_bytes().splitlines()):
        c = next(c for c in cases if c["id"] == h["case"])
        m = next(m for m in c["models"] if m["id"] == h["model"])
        local = execute(c, m)
        rows = []
        for p in h["paths"]:
            path = execute(c, m, p["ks"])
            fees = [
                next(s for s in h["states"] if s["history"] == p["ks"][:i])["quotes"][k]["step_us"]
                for i, k in enumerate(p["ks"])
            ]
            assert path == dict(
                ks=p["ks"],
                drain_us=p["drain_us"],
                fees=fees,
                outputs={r["id"]: r["private_target"] for r in c["requests"]},
            )
            assert (local == path) == p["local"]
            rows.append(dict(case=c["id"], model=m["id"], local=local == path, **path))
        assert local["ks"] == h["local_ks"] and local["drain_us"] == h["local_us"]
        best = min(r["drain_us"] for r in rows)
        assert best == h["fastest_us"] and [r["ks"] for r in rows if r["drain_us"] == best] == h["fastest_ks"]
        yield from rows


def probe(out):
    run(INPUT, out)
    contrast(INPUT, out)
    cases = json.loads(INPUT.read_bytes())["cases"]
    for c in cases:
        for m in c["models"]:
            events = []
            try:
                execute(c, m, [0, 2], events)
            except ValueError as exc:
                rejection = str(exc)
            else:
                raise AssertionError("overflow accepted")
            try:
                search = enumerate_paths(c, 6, m)
                search = [search["fastest_ks"], search["fastest_us"]]
            except ValueError as exc:
                search = str(exc)
            yield dict(
                case=c["id"],
                model=m["id"],
                regular=execute(c, m),
                search=search,
                forced=rejection,
                selected=sum(e["event"] == "select" for e in events),
                last_release=max(e["t_us"] for e in events if e["event"] == "release"),
            )
    (out / "hindsight.jsonl").write_bytes(OLD.read_bytes())
    try:
        check(INPUT, out)
    except ValueError as exc:
        yield dict(audit=str(exc))
    else:
        yield dict(audit="accepted")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        rows = list(original() if sys.argv[1:] == ["paths"] else probe(Path(tmp) / "run"))
    for row in rows:
        print(json.dumps(row, sort_keys=True))
