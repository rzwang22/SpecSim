"""Run the same synthetic counterexamples in a selected checkout, keeping only stable evidence."""
import argparse
from contextlib import redirect_stdout
import csv
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.cwd()))
from experiments.E007.check import check
from experiments.E007.contrast import contrast
from specsim.e007 import run


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def coverage(tmp):
    cfg, out = ROOT / "cases.json", tmp / "out"
    run(cfg, out)
    check(cfg, out)
    contrast(cfg, out)
    with (out / "events.jsonl").open(encoding="utf-8") as f:
        for event in map(json.loads, f):
            if event["event"] in ("gap", "end"):
                yield dict(file="events.jsonl", row=event)
    for name in ("summary.csv", "contrasts.csv", "members.csv", "pairs.csv", "counts.csv"):
        if (out / name).exists():
            for row in read(out / name):
                yield dict(file=name, row=row)
    with (out / "comparisons.jsonl").open(encoding="utf-8") as f:
        for item in map(json.loads, f):
            yield dict(file="comparisons.jsonl", row=item)


def sample(tmp, key, policies=None):
    case = next(c for c in json.loads(Path("experiments/E007/cases.json").read_bytes())["cases"]
                if c["id"] == key)
    if key == "main":
        case["models"] = [m for m in case["models"] if m["id"] == "bucket2"]
    if policies:
        case["policies"] = policies
    cfg, out = tmp / "input.json", tmp / "data"
    cfg.write_text(json.dumps(dict(cases=[case])), encoding="utf-8")
    run(cfg, out)
    check(cfg, out)
    return cfg, out


def exporting(tmp):
    for key in ("zero", "empty", "missing", "emptytree", "target", "subset", "existing"):
        dst = tmp / key
        dst.mkdir()
        cfg, out = sample(dst, key if key not in ("subset", "existing") else "main",
                          ["trim", "efficiency"] if key == "subset" else None)
        if key == "existing":
            (out / "quotes.csv").write_bytes(b"keep\n")
        error = None
        try:
            contrast(cfg, out)
        except (OSError, IndexError, ValueError, KeyError) as exc:
            error = type(exc).__name__
        with (out / "events.jsonl").open(encoding="utf-8") as f:
            ends = [e for e in map(json.loads, f) if e["event"] == "end"]
        files = {}
        for name in ("contrasts", "quotes", "members", "pairs", "counts"):
            path = out / (name+".csv")
            if path.exists():
                with path.open(encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    files[name] = dict(header=reader.fieldnames, rows=list(reader))
        yield dict(example=key, error=error, files=files, ends=ends)


def audit(tmp):
    from hashlib import sha256
    from experiments.E007.hindsight import enumerate_paths

    post = None
    if Path("experiments/E007/check_analysis.py").exists():
        from experiments.E007.check_analysis import check as post
    cfg, out = sample(tmp, "main")
    contrast(cfg, out)
    case = json.loads(cfg.read_bytes())["cases"][0]
    history = enumerate_paths(case, case["budgets"][0], case["models"][0])
    plan = tmp / "plan"
    plan.write_text(json.dumps([{k: history[k] for k in ("case", "model", "budget")}]), encoding="utf-8")
    (out / "hindsight.jsonl").write_text(json.dumps(history)+"\n", encoding="utf-8")
    if post:
        post(cfg, out, plan=plan)
    focus = "main-bucket2-efficiency-B6"
    for file, column, changed in (
        ("quotes.csv", "step_us", "21"), ("quotes.csv", "numerator", "3810"),
        ("contrasts.csv", "vs_trim_us", "9"), ("contrasts.csv", "ar_us", "25"),
        ("quotes.csv", "duplicate", None), ("contrasts.csv", "status", "gap"),
        ("contrasts.csv", "ar_reused", "True"), ("hindsight.jsonl", "paths", None),
    ):
        f = out / file
        original = f.read_bytes()
        if file.endswith(".csv"):
            data = read(f)
            row = next(r for r in data if r["case_id"] == focus and r.get("chosen", "True") == "True")
            old = row.copy()
            if column == "duplicate":
                data.append(row)
            else:
                row[column] = changed
            with f.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=list(old), lineterminator="\n")
                writer.writeheader()
                writer.writerows(data)
        else:
            data = json.loads(original)
            old = data["paths"].pop()
            f.write_text(json.dumps(data)+"\n", encoding="utf-8")
        check(cfg, out)
        verdict = "unavailable"
        if post:
            try:
                post(cfg, out, plan=plan)
            except ValueError as exc:
                verdict = str(exc)
            else:
                raise AssertionError(column)
        yield dict(file=file, column=column, before=old, changed=changed,
                   original_sha256=sha256(original).hexdigest(), modified_sha256=sha256(f.read_bytes()).hexdigest(),
                   primary="accepted", final=verdict)
        f.write_bytes(original)


PROBES = {"a": coverage, "b": exporting, "c": audit}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=PROBES)
    with TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
        rows = list(PROBES[parser.parse_args().stage](Path(temp)))
    for row in rows:
        print(json.dumps(row, ensure_ascii=False, sort_keys=True))
