"""Reproduce E009-A0 through two separate CLI processes, without importing either audit."""

from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
TABLES = "works steps requests allocations candidates summary quotes tokens intervals".split()
GOOD = {
    "unchanged": "normal",
    "unchanged_gap": "gap",
    "swap_pending": "normal",
    "swap_pending_gap": "gap",
    "swap_retire": "normal",
    "swap_retire_gap": "gap",
    "interleave": "normal",
    "three_siblings": "family",
    "subtree": "family",
    "next_root": "rounds",
    "arrival_at_sync": "arrival",
    "arrival_at_gap": "cutoff",
    "two_discards": "two_pools",
}
BAD = {
    "child_first": "family",
    "duplicate_pending": "normal",
    "missing_pending": "normal",
    "gap_missing_pending": "gap",
    "cutoff_missing_pending": "cutoff",
    "duplicate_retire": "normal",
    "missing_retire": "normal",
    "duplicate_gap_retire": "gap",
    "missing_gap_retire": "gap",
    "missing_before_next_step": "rounds",
    "replace_with_duplicate": "normal",
    "pending_path": "normal",
    "retire_path": "normal",
    "pending_producer": "normal",
    "retire_producer": "gap",
    "stale_round": "rounds",
    "pending_other_request": "normal",
    "retire_other_request": "normal",
    "same_id_other_pool": "two_pools",
    "wrong_work": "normal",
    "early_prepared": "normal",
    "before_commit": "normal",
    "before_discard": "gap",
    "after_stop": "gap",
    "post_stop_commit": "normal",
    "before_final_notice": "cutoff",
    "discard_identity": "gap",
    "pick_order": "normal",
}


def config(name):
    base = "gap" if name in ("gap", "cutoff", "two_pools") else "normal"
    raw = (HERE / (base + ".json")).read_bytes()
    if name == base:
        return raw
    data = json.loads(raw)
    case, = data["cases"]
    a, b = case["requests"]
    if name == "family":
        a["drafts"][""] += ["ab", "y"]
        a["scores"][""] = [["a", 700], ["ab", 600], ["x", 200], ["y", 100]]
    elif name == "rounds":
        a.update(limit=4, private_target="abcd")
        a["drafts"]["ab"] = ["abc", "abx"]
        a["scores"]["ab"] = [["abc", 800], ["abx", 200]]
    elif name in ("arrival", "cutoff"):
        case["requests"].append(dict(a, id="T", arrival_us=10 if name == "arrival" else 2))
    elif name == "two_pools":
        # Same paths and physical producer. The request is part of node identity.
        case["m"] = 3
        case["requests"].append(dict(a, id="C"))
    else:
        raise ValueError(name)
    return json.dumps(data, sort_keys=True).encode()


def source(folder, name):
    folder.mkdir()
    cfg, original = folder / "input.json", folder / "original"
    cfg.write_bytes(config(name))
    subprocess.run(
        [sys.executable, "-m", "specsim.e008", "--config", cfg, "--output-dir", original],
        check=True, stdout=subprocess.DEVNULL,
    )
    return cfg, original


def mutate(rows, name):
    """Return the real observation point for a conflict or a missing callback."""
    def find(kind, rid="A", step=1, **values):
        return next(e for e in rows if e["event"] == kind and e["request_id"] == rid
                    and e["step"] == step and all(e[k] == v for k, v in values.items()))

    def swap(a, b):
        if a["t_us"] != b["t_us"]:
            raise ValueError("not simultaneous")
        i, j = rows.index(a), rows.index(b)
        rows[i], rows[j] = b, a

    def insert(item, anchor, after=False, copy=False):
        if item["t_us"] != anchor["t_us"]:
            raise ValueError("not simultaneous")
        if copy:
            item = deepcopy(item)
        else:
            rows.remove(item)
        rows.insert(rows.index(anchor) + int(after), item)
        return item

    p, x = (find("pending", path=path) for path in ("a", "x"))
    r, y = (find("retire", path=path) for path in ("a", "x"))
    if name.startswith("unchanged"):
        return
    if name.startswith("swap_pending"):
        swap(p, x)
    elif name.startswith("swap_retire"):
        swap(r, y)
    elif name == "interleave":
        swap(p, x)
        insert(find("draft_read", "B"), p)
        insert(find("pending", "B"), p)
        swap(r, y)
        for kind in ("accept", "commit", "retire"):
            insert(find(kind, "B"), r)
    elif name == "three_siblings":
        insert(find("pending", path="y"), p)
        insert(x, p)
    elif name == "subtree":
        # a, x, ab, y. The parent remains before its child.
        insert(x, find("pending", path="ab"))
    elif name == "next_root":
        for kind in ("pending", "retire"):
            swap(find(kind, step=2, path="abc"), find(kind, step=2, path="abx"))
    elif name in ("arrival_at_gap", "arrival_at_sync"):
        swap(p, x)
        swap(r, y)
    elif name == "two_discards":
        swap(p, x)
        insert(find("draft_read", "C"), p)
        insert(find("pending", "C", path="x"), p)
        swap(r, y)
        insert(find("discard", "C"), r)
        insert(find("retire", "C", path="x"), r)
    elif name == "child_first":
        return insert(find("pending", path="ab"), p)
    elif name.startswith("duplicate_"):
        item = p if name == "duplicate_pending" else r
        return insert(item, item, after=True, copy=True)
    elif name in ("missing_pending", "gap_missing_pending", "cutoff_missing_pending"):
        rows.remove(x)
        if name == "cutoff_missing_pending":
            return find("arrival", "T")
        return find("prepared", None) if name == "missing_pending" else find("discard")
    elif name in ("missing_retire", "missing_gap_retire", "missing_before_next_step"):
        rows.remove(y)
        return find("step", None, step=2) if name == "missing_before_next_step" else find("stop")
    elif name == "replace_with_duplicate":
        rows[rows.index(y)] = second = deepcopy(r)
        return second
    elif name in ("pending_path", "retire_path", "pending_producer", "retire_producer",
                  "pending_other_request", "retire_other_request"):
        item = p if name.startswith("pending") else r
        field, value = {"path": ("path", "x"), "producer": ("producer", "other.D"),
                        "request": ("request_id", "B")}[name.split("_")[-1]]
        item[field] = value
        return item
    elif name == "stale_round":
        item = find("retire", step=2, path="abc")
        item["round_id"] = 1
        return item
    elif name == "same_id_other_pool":
        # C's first retirement now tries to retire A's same-named node twice.
        item = find("retire", "C", path="a")
        insert(find("discard", "C"), y)
        insert(item, y)
        item["request_id"] = "A"
        return item
    elif name == "wrong_work":
        r["work_id"] = p["work_id"]
        return r
    elif name == "early_prepared":
        return insert(find("prepared", None), x)
    elif name == "before_commit":
        return insert(r, find("commit"))
    elif name == "before_discard":
        return insert(r, find("discard"))
    elif name == "after_stop":
        return insert(y, find("stop"), after=True)
    elif name == "post_stop_commit":
        return insert(find("commit"), find("stop"), after=True, copy=True)
    elif name == "before_final_notice":
        return insert(find("discard"), find("arrival", "T"))
    elif name in ("discard_identity", "pick_order"):
        item = find("discard") if name == "discard_identity" else find("select", None)
        item["selected" if name == "discard_identity" else "picks"].reverse()
        return item
    else:
        raise ValueError(name)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reseal(original, trial, name):
    shutil.copytree(original, trial)
    trace, manifest = trial / "events.jsonl", trial / "manifest.json"
    lines = trace.read_bytes().splitlines(keepends=True)
    rows = [e for e in map(json.loads, lines) if "-global-" in e["case_id"]]
    first = len(lines) - len(rows)
    assert rows and all("-ar_single" in json.loads(line)["case_id"] for line in lines[:first])
    old = deepcopy(rows)
    anchor = mutate(rows, name)
    assert (rows == old) == name.startswith("unchanged")
    if name in GOOD:
        assert sorted(rows, key=lambda e: e["seq"]) == old
    origins = [e["seq"] for e in rows]
    for i, row in enumerate(rows, 1):
        row["seq"] = i
    encoded = [json.dumps(e, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
               for e in rows]
    trace.write_bytes(b"".join(lines[:first] + encoded))
    meta = json.loads(manifest.read_bytes())
    meta["events"] = first + len(rows)
    for file in meta["sha256"]:
        if file != trace.name:
            assert (trial / file).read_bytes() == (original / file).read_bytes()
        meta["sha256"][file] = digest(trial / file)
    manifest.write_text(json.dumps(meta, sort_keys=True) + "\n")
    return dict(
        case=rows[0]["case_id"], events=meta["events"], sha256=digest(trace),
        moved=[[i, s] for i, s in enumerate(origins, 1) if i != s],
        anchor={k: anchor.get(k) for k in ("seq", "step", "request_id", "event", "path", "node_id")}
        if anchor else None,
    )


def cli(args, key):
    p = subprocess.run([sys.executable, *args], text=True, capture_output=True)
    if p.returncode == 0:
        if args[0] == "-S" and "13 tables" not in p.stdout:
            raise RuntimeError(p.stdout)
        return "ok"
    error = p.stderr.split("error: ")[-1].strip()
    if (p.returncode != 2 or key not in error or "Traceback" in p.stderr
            or "manifest.json" in error or "No such file" in error):
        raise RuntimeError(p.stderr)
    return error


def observe(name, cfg, original):
    with TemporaryDirectory() as tmp:
        trial, out = Path(tmp) / "trial", Path(tmp) / "fresh"
        record = reseal(original, trial, name)
        audit = cli(["-S", "experiments/E008/check.py", trial, "--config", cfg], record["case"])
        replay = cli(["-m", "specsim.e008", "--events", trial / "events.jsonl",
                      "--output-dir", out], record["case"])
        equal = []
        if replay == "ok":
            assert {p.stem for p in out.glob("*.csv")} == set(TABLES)
            equal = [t for t in TABLES if (out / (t+".csv")).read_bytes() == (original / (t+".csv")).read_bytes()]
        elif out.exists():
            raise RuntimeError("failed replay left output")
        return dict(name=name, **record, audit=audit, replay=replay, equal=equal)


def generate(dest):
    dest.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp, (dest / "decisions.jsonl").open("x") as f:
        inputs = {}
        for name, variant in (GOOD | BAD).items():
            if variant not in inputs:
                cfg, original = inputs[variant] = source(Path(tmp)/variant, variant)
                if variant in ("normal", "gap"):
                    shutil.copyfile(original / "events.jsonl", dest / (variant + ".jsonl"))
            result = observe(name, *inputs[variant])
            print(json.dumps(result, sort_keys=True), file=f)
            print(name, "input", result["audit"] == "ok", "replay", result["replay"] == "ok",
                  "equal", len(result["equal"]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    generate(parser.parse_args().output_dir)
