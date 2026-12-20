"""Small legal sources and isolated, resealed edits. Never modify archived runs."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from itertools import groupby
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path.cwd()))
from experiments.E008.fixtures import inputs, roots, simple
from specsim.e008 import run, rebuild


def source(name):
    if name in ("draftgap", "targetgap", "zeros"):
        return next(c for c in inputs("edges") if c["id"] == name)
    multi = name in ("both", "direct")
    a = roots("A", 0, "ab")
    a.update(depth=1, budget=2, capacity=2)
    a["drafts"][""] = ["a"]
    a["scores"][""] = [["a", 950]]
    b = roots("B", 0 if multi else 10, "cd" if multi else "z")
    if multi:
        b["drafts"][""] = ["c"]
        b["scores"][""] = [["c", 900]]
    return simple(
        [a, b],
        m=2 if multi else 1,
        id=name,
        x=1,
        y=0 if name == "direct" else 2,
        budgets=[4 if multi else 2],
        policies=["global"],
    )


def generate(folder, name):
    cfg, original = folder / "input.json", folder / "original"
    cfg.write_text(json.dumps(dict(cases=[source(name)])))
    with redirect_stdout(StringIO()):
        run(cfg, original)
    return cfg, original


B = {
    change: "single"
    for change in """
early_arrival stop_first verdict_first no_prepared twice_prepared late_publication
repeat_commit after_commit_accept early_retirement early_selection missing_pending
external_deps queue_stage arrival_physical foreign_ready commit_members
node_extra pick_extra allocation_extra payload_extra verify_extra snapshot_extra
snapshot_round node_round pick_phase allocation_cap payload_id verify_count
""".split()
}
B.update(
    interleaved="both",
    incomplete_sync="direct",
    missing_member="both",
    zero_deps="zeros",
    late_gap="targetgap",
    fake_prepared="draftgap",
    gap_identity="draftgap",
    missing_recycle="targetgap",
)
CONTROLS = ("single", "both", "draftgap", "targetgap", "zeros")


def first(rows, kind, **match):
    return next(e for e in rows if e["event"] == kind and all(e[k] == v for k, v in match.items()))


def before(rows, moving, anchor):
    for e in moving:
        if e["t_us"] != anchor["t_us"]:
            raise ValueError("cross-time edit")
        rows.remove(e)
    i = rows.index(anchor)
    rows[i:i] = moving


def edit(rows, change):
    def one(kind, **values):
        return first(rows, kind, **values)

    if change == "early_arrival":
        before(rows, [one("arrival", request_id="B"), one("enqueue", request_id="B")], one("recycle"))
    elif change == "stop_first":
        before(rows, [one("stop")], one("commit"))
    elif change in ("verdict_first", "interleaved"):
        r = "B" if change == "interleaved" else "A"
        before(rows, [one("verdict", request_id=r)], one("target_read", request_id=r, offset=1))
    elif change in ("no_prepared", "missing_recycle", "missing_pending"):
        rows.remove(one(change.split("_")[-1]))
    elif change in ("twice_prepared", "repeat_commit"):
        e = one(change.split("_")[-1])
        rows.insert(rows.index(e), dict(e))
    elif change == "late_publication":
        before(rows, [one("pending")], one("create", stage="X"))
    elif change == "after_commit_accept":
        before(rows, [one("commit")], one("accept"))
    elif change == "early_retirement":
        before(rows, [one("retire")], one("commit"))
    elif change == "early_selection":
        before(rows, [one("select")], one("prepared"))
    elif change == "missing_member":
        before(rows, [one("prepared")], one("draft_read", request_id="B"))
    elif change == "incomplete_sync":
        before(rows, [one("returned"), one("sync")], one("verdict", request_id="B"))
    elif change == "external_deps":
        one("arrival")["deps"] = ["imaginary"]
    elif change == "zero_deps":
        one("stop")["deps"] = ["imaginary"]
    elif change == "queue_stage":
        one("enqueue")["stage"] = "D"
    elif change == "arrival_physical":
        e = one("release", stage="Y")
        one("arrival", request_id="B").update(
            {k: e[k] for k in ("work_id", "stage", "resource", "batch_id", "members", "deps")}
        )
    elif change == "foreign_ready":
        one("ready", stage="V")["work_id"] = one("start", stage="X")["work_id"]
    elif change == "commit_members":
        one("commit")["members"] = ["B"]
    elif change == "late_gap":
        before(rows, [one("create", stage="Y")], one("gap"))
    elif change == "fake_prepared":
        event = dict(one("release", stage="D"), event="prepared")
        rows.insert(rows.index(one("arrival", request_id="T")), event)
    elif change == "gap_identity":
        one("gap")["branch_id"] = ""
    else:
        group, field = change.split("_")
        target = dict(
            node=one("draft_read")["nodes"][0],
            snapshot=one("draft_read")["snapshot"],
            pick=one("select")["picks"][0],
            allocation=one("select")["allocations"][0],
            payload=one("sent")["payload"][0],
            verify=one("start", stage="V")["inputs"][0],
        )[group]
        k, v = {
            "extra": ("future_target", "?"),
            "round": ("round_id", True),
            "phase": ("phase", 2.0),
            "cap": ("cap", 2.0),
            "id": ("request_id", "B"),
            "count": ("rows", 2.0),
        }[field]
        assert target.get(k) != v or type(target.get(k)) != type(v)
        target[k] = v


def evaluate(folder, cfg, original, action=None, ar=False):
    out = folder / "trial"
    shutil.copytree(original, out)
    trace = out / "events.jsonl"
    records = list(map(json.loads, trace.read_bytes().splitlines()))
    groups = {k: list(g) for k, g in groupby(records, key=lambda r: r["case_id"])}
    key = next(k for k in groups if k.endswith("-ar_single") == ar)
    rows = groups[key]
    prior = json.loads(json.dumps(rows))
    if action:
        action(rows)
    changed = [e["seq"] for i, e in enumerate(rows, 1) if e["seq"] != i]
    removed = [e["seq"] for e in prior if e["seq"] not in {r["seq"] for r in rows}]
    edits = [e for e in rows if e != prior[e["seq"] - 1]]
    for i, e in enumerate(rows, 1):
        e["seq"] = i
    lines = [json.dumps(e, sort_keys=True) + "\n" for group in groups.values() for e in group]
    trace.write_text("".join(lines))
    manifest = out / "manifest.json"
    meta = json.loads(manifest.read_bytes())
    meta["events"] = len(lines)
    meta["sha256"] = {name: sha256((out / name).read_bytes()).hexdigest() for name in meta["sha256"]}
    manifest.write_text(json.dumps(meta))
    cli = subprocess.run(
        [sys.executable, "-S", "experiments/E008/check.py", out, "--config", cfg],
        text=True,
        capture_output=True,
    )
    if cli.returncode not in (0, 2) or "Traceback" in cli.stderr or "manifest.json" in cli.stderr:
        raise RuntimeError(cli.stderr)
    result = dict(
        case=key,
        events=len(lines),
        moved=changed,
        removed=removed,
        edited=edits,
        audit=cli.stderr.strip().split("error: ")[-1] if cli.returncode else "ok",
    )
    replay = folder / "replay"
    try:
        rebuild(trace, replay)
    except ValueError as exc:
        result["replay"] = str(exc)
    else:
        result["replay"] = "ok"
        result["different_tables"] = sorted(
            p.name for p in replay.glob("*.csv") if p.read_bytes() != (original / p.name).read_bytes()
        )
    return result


def probe(name, action=None, ar=False):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        return evaluate(root, *generate(root, name), action, ar)


def study():
    for name in CONTROLS:
        yield dict(change="control-" + name, **probe(name))
    for case, name in B.items():
        yield dict(change=case, **probe(name, lambda rows: edit(rows, case)))


if __name__ == "__main__":
    if "--sample" in sys.argv:
        with TemporaryDirectory() as root:
            _, folder = generate(Path(root), "single")
            for line in (folder / "events.jsonl").read_text().splitlines():
                if "global" in json.loads(line)["case_id"]:
                    print(line)
        sys.exit()
    for row in study():
        print(json.dumps(row, sort_keys=True))
