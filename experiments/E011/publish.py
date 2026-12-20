"""Small reproducible public subset of the verified raw export."""

from collections import defaultdict
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

VOLATILE = "code_sha dirty python pythonhashseed dependencies simulation_wall_ns selection_wall_ns".split()


def table(src, name):
    with (src / (name + ".csv")).open(newline="") as f:
        yield from csv.DictReader(f)


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def publish(raw, out):
    out.mkdir()
    meta = json.loads((raw / "manifest.json").read_bytes())
    for key in VOLATILE:
        meta.pop(key)
    for name, digest in meta["sha256"].items():
        if sha256((raw / name).read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    dump(out / "manifest.json", meta)
    for name in ("runs.csv", "fixed.csv", "interaction.csv"):
        shutil.copyfile(raw / name, out / name)
    with (out / "pairs.csv.gz").open("xb") as dest:
        with gzip.GzipFile(filename="", mode="wb", fileobj=dest, mtime=0) as f:
            f.write((raw / "pairs.csv").read_bytes())

    runs = list(table(raw, "runs"))
    examples = out / "examples"
    examples.mkdir()
    targets = {
        r["case_id"]: r["flow"]
        for r in runs
        if r["study"] in ("c1", "c2", "c3", "c4")
        and r["policy"] == "deadline_tree" and r["objective"] == "base"
        and r["rule"] == ("deadline" if r["study"] == "c1" else "fill")
    }
    prefix = defaultdict(list)
    for kind in ("events", "registrations"):
        with (raw / (kind + ".jsonl")).open("rb") as f:
            for line in f:
                event = json.loads(line)
                key = event.pop("case_id")
                case = targets.get(key)
                if case:
                    with (examples / f"{case}.{kind}.jsonl").open("ab") as dst:
                        dst.write(line)
                    if kind == "events":
                        prefix[case].append(event)

    first = []
    for a, b in [("shift", "wrong"), ("sib", "other"), ("gain", "one"), ("one", "none")]:
        left, right = next((x, y) for x, y in zip(prefix[a], prefix[b]) if x != y)
        if not left["event"] == right["event"] == "target_read":
            raise ValueError((a, b, left["seq"]))
        first.append(dict(flows=[a, b], equal_through=left["seq"] - 1,
                          first_difference=left["event"], request=left["request_id"], t_us=left["t_us"]))
    dump(out / "prefixes.json", first)

    def key(row):
        return row["case_id"], row["request_id"]

    ids = {r["case_id"] for r in runs if r["flow"] == "mixed" and r["model"] == "no4"
           and r["objective"] in ("uniform", "tiered") and r["rule"] in ("deadline", "fill")}
    people = {key(r): r for r in table(raw, "requests") if r["case_id"] in ids}
    times = defaultdict(list)
    for r in table(raw, "slo_tokens"):
        if key(r) in people:
            times[key(r)].append(int(r["delivered_us"]))
    details = []
    for p in table(raw, "slo_requests"):
        if key(p) not in people:
            continue
        info = people[key(p)]
        details.append(dict(
            **{k: info[k] for k in ("case_id", "request_id", "arrival_us", "admit_us", "first_commit_us")},
            **{k: p[k] for k in ("first_budget_us", "period_us", "prefix_ok", "first_late_j")},
            token_us=json.dumps(times[key(p)], separators=(",", ":")),
        ))
    with (out / "mixed.csv").open("x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(details[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(details)


if __name__ == "__main__":
    publish(Path(sys.argv[1]), Path(sys.argv[2]))
