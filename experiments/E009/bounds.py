"""Independent check by forward expansion of reachable end times, retaining tied first actions."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.E009.check import check as check_input
from specsim.experiment_config import decode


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
        or not isinstance(proof["first"], list)
        or any(type(x) is not int for x in proof["first"])
        or proof["first"] != sorted(times[-1][best])
    ):
        raise ValueError(f"{case['id']} expected {best} with first {times[-1][best]}")


def checked_index(raw):
    rows = {}
    for group in ("c1", "c2", "c3", "c4", "c5"):
        config = ROOT / "experiments/E009" / (group + ".json")
        for key, item in check_input(config, raw / group).items():
            rows[group, key] = dict(item, group=group)
    return rows


def check(raw, proofs):
    rows = checked_index(raw).copy()
    cases = {r["id"]: r for r in decode((ROOT / "experiments/E009/c2.json").read_bytes())["cases"]}
    seen = {}
    for line in (proofs / "anchors.jsonl").read_bytes().splitlines():
        item = decode(line)
        if not isinstance(item, dict):
            raise ValueError(f"anchors expected object observed {item!r}")
        group, key = item.get("group"), item.get("case_id")

        def error(field, wanted, found):
            raise ValueError(f"{key} {field} expected {wanted!r} observed {found!r}")

        if not isinstance(group, str) or not isinstance(key, str) or (group, key) not in rows:
            error("group/case_id", "one unmatched trial", (group, key))
        expected = rows.pop((group, key))
        extra = {"path", "first", "minimum", "gap_us"} if group == "c2" else set()
        if set(item) != set(expected) | extra:
            error("fields", sorted(set(expected) | extra), sorted(item))
        for field, wanted in expected.items():
            if json.dumps(item[field]) != json.dumps(wanted):
                error(field, wanted, item[field])
        if group == "c2":
            cohort = item["flow"], item["policy"] == "ar_single"
            cert = {k: item[k] for k in ("minimum", "first", "path")}
            if cohort not in seen:
                try:
                    if not isinstance(cert["path"], list):
                        raise ValueError("path must be a list")
                    validate(cases[cohort[0]], cohort[1], cert)
                except ValueError as exc:
                    error("minimum/first/path", str(exc), cert)
                seen[cohort] = cert
            for field, wanted in seen[cohort].items():
                if json.dumps(cert[field]) != json.dumps(wanted):
                    error(field, wanted, cert[field])
            gap = expected["drain_us"] - cert["minimum"]
            if type(item["gap_us"]) is not int or item["gap_us"] != gap or gap < 0:
                error("gap_us", gap, item["gap_us"])
    if rows:
        group, key = next(iter(rows))
        raise ValueError(f"{key} {group} expected one anchor observed missing")
    if len(seen) != 120:
        raise ValueError(f"FIFO optima expected 120 observed {len(seen)}")
    print("Forward reachability matched all 120 FIFO optima and 2951 trial identities")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
