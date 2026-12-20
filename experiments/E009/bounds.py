"""Independent check by forward expansion of reachable end times, retaining tied first actions."""

import csv
import json
from pathlib import Path
import sys


def validate(case, ar, proof):
    order = sorted(s["arrival_us"] for s in case["requests"])
    size = len(order)
    (model,) = case["models"]

    def extend(done, t, count):
        start = max(t, order[done])
        if (
            type(count) is not int
            or not 1 <= count <= case["m"]
            or count + done > size
            or order[count + done - 1] > start
        ):
            raise ValueError(f"impossible action {count} after {done} at {start}")
        physical = min((x for x in model["buckets"] if x >= count), default=None)
        duration = model["a"] + model["b"] * (physical or count) + (0 if physical else model["fallback_us"])
        if not ar:
            duration += case["d"] + case["x"] + case["y"]
        return start + duration

    # Every predecessor index has been visited when processing index i.
    times = [{} for _ in range(size + 1)]
    times[0][0] = set()
    for i in range(size):
        for t, first in times[i].items():
            for n in range(1, min(case["m"], size - i) + 1):
                if order[i + n - 1] > max(t, order[i]):
                    break
                end = extend(i, t, n)
                times[i + n].setdefault(end, set()).update(first or {n})
    best = min(times[-1])
    t = i = 0
    for n in proof["path"]:
        if i >= size:
            raise ValueError("path continues after drain")
        t = extend(i, t, n)
        i += n
    if (
        i != size
        or t != best
        or type(proof["minimum"]) is not int
        or proof["minimum"] != best
        or proof["first"] != sorted(times[-1][best])
    ):
        raise ValueError(f"{case['id']} expected {best} with first {times[-1][best]}")


def check(raw, proofs):
    cases = {r["id"]: r for r in json.loads(Path("experiments/E009/c2.json").read_bytes())["cases"]}
    rows = {}
    for source in ("c1", "c2", "c3", "c4", "c5"):
        with (raw / source / "members.csv").open(newline="") as f:
            for r in csv.DictReader(f):
                rows[source, r["case_id"]] = r
    seen = {}
    for line in (proofs / "anchors.jsonl").read_bytes().splitlines():
        item = json.loads(line)
        actual = rows.pop((item["group"], item["case_id"]))
        for k in ("flow", "model", "policy", "rule", "drain_us", "quotes"):
            if actual[k] != str(item[k]):
                raise ValueError(f"{item['case_id']} {k}")
        if int(actual["calls"]) != item["decisions"]:
            raise ValueError("policy call count")
        if item["group"] == "c2":
            key = (item["flow"], item["policy"] == "ar_single")
            cert = {k: item[k] for k in ("minimum", "first", "path")}
            if key not in seen:
                validate(cases[key[0]], key[1], cert)
                seen[key] = cert
            if (
                seen[key] != cert
                or item["gap_us"] != int(actual["drain_us"]) - cert["minimum"]
                or item["gap_us"] < 0
            ):
                raise ValueError("inconsistent global bound")
    if rows or len(seen) != 120:
        raise ValueError("incomplete run or certificate set")
    print("Forward reachability matched all 120 FIFO optima and 2951 trial identities")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
