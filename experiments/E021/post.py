"""No-model status for new measurements. Rebuild expected actions, never reuse a pass flag."""

from collections import Counter
from functools import cache
from itertools import zip_longest
import json, sys, zlib
from pathlib import Path
from experiments.E019.reference import expected, name
from experiments.E020.actual import snapshot


@cache
def baseline(f, a):
    _, raw = expected(name(f, a, 0, 0))
    events = raw["events"]
    keys = [[e["step"], e["stage"], e["physical_key"]] for e in events if e["event"] == "start"]
    paths = {e["step"]: e["winner"]["ids"] for e in events if e["event"] == "select"}
    return keys, paths


def diagnose(data):
    count = Counter(dict.fromkeys(("ppm", "q", "id", "selection", "key", "visited", "output"), 0))
    first = {}
    missed = 0
    by_flow = {}
    for b, x, a, rec in data:
        f = x["flow"]
        loc = [b, f, x["arm"], x["rep"]]
        missed += rec["counts"]["unvisited"]

        def mark(tag, step, i, actual, gold):
            if actual == gold:
                return
            count[tag] += 1
            where = loc + [step, i, tag, actual, gold]
            first.setdefault(tag, where)
            by_flow.setdefault("/".join(map(str, loc)), {}).setdefault(tag, where)

        for j, i, k, v, t in rec["bad"]:
            mark(k, j, i, v, t)
        keys, paths = baseline(f, a)
        for j, r in enumerate(x["rounds"], 1):
            mark("selection", j, None, r["d"]["choice"]["ids"] if r["d"] else None, paths.get(j))
        for u, v in zip_longest([h[:3] for h in rec["jobs"]], keys):
            mark("key", (u or v)[0], None, u, v)
    return dict(
        status="incomparable" if count["output"] or count["visited"] else "comparable",
        counts=dict(count),
        differences=sum(count.values()),
        first=next(iter(first.values()), None),
        first_by_kind=first,
        by_flow=by_flow,
        first_output=first.get("visited", first.get("output")),
        unvisited=missed,
        path_changed=bool(count["key"] or count["selection"]),
    )


def assess(folder, version="E020", formal=False):
    try:
        if version == "E021":
            from .reader import content

            return diagnose(content(folder, formal)[2])
        if version != "E020":
            raise ValueError("unknown protocol")
        return diagnose(
            (z["seed"], x, x["arm"], r)
            for z, records in snapshot(folder, formal)
            for x, r in zip(z["runs"], records, strict=True)
        )
    except (
        ValueError,
        KeyError,
        AttributeError,
        IndexError,
        TypeError,
        OSError,
        zlib.error,
        EOFError,
        ZeroDivisionError,
    ) as e:
        return dict(status="invalid", error=str(e))


def main():
    version, root, target = sys.argv[1:]
    root, target = Path(root), Path(target)
    target.mkdir(parents=True, exist_ok=False)
    status = assess(root, version)
    (target / "status.json").write_text(json.dumps(status, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in status.items() if k != "by_flow"}, ensure_ascii=False))
    if version == "E021" and status["status"] in ("comparable", "incomparable"):
        from .publish import report

        report(root, target)
    if status["status"] != "comparable":
        raise SystemExit(2)
    if version == "E020":
        from experiments.E020.analysis import report

        for result in report(root, target):
            print(result["block"], result["deploy"]["P0/2/all"]["delta"])


if __name__ == "__main__":
    main()
