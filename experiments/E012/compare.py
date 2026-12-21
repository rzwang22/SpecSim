"""Only compare decisions until the first physically different action."""

import csv
import json
from collections import defaultdict
from itertools import groupby
from .codec import unpack


def rows(path, table):
    with (path / (table + ".csv")).open(newline="") as f:
        yield from csv.DictReader(f)


def logs(path):
    with (path / "events.jsonl").open() as f:
        for key, group in groupby(map(json.loads, f), lambda e: e["case_id"]):
            yield key, list(group)


def actions(events):
    steps = defaultdict(list)
    for event in events:
        steps[event["step"]].append(event)
    result = []
    for i, step in steps.items():
        if not i:
            continue
        starts = [e for e in step if e["event"] == "start"]
        v = next(e for e in starts if e["stage"] == "V")
        s = next((e for e in step if e["event"] == "select"), None)
        bids = sorted([[e["request_id"], unpack(e["path"])] for e in step if e["event"] == "pending"])
        parts = v["inputs"]
        chosen = sorted([[p["request_id"], unpack(path)] for p in parts for path in p["paths"]])
        hits = [[e["request_id"], unpack(e["path"])] for e in step if e["event"] == "accept"]
        result.append(
            dict(
                t=starts[0]["t_us"],
                members=v["members"],
                roots=[unpack(p["prefix"]) for p in parts],
                picks=chosen,
                pool=bids,
                rows=[p["rows"] for p in parts],
                P=v["execution"]["P"],
                cost=sum(j["duration_us"] for j in starts),
                seq=(s or v)["seq"],
                accepted=len(hits),
                hits=hits,
            )
        )
    return result


def divergence(a, b):
    for step, (new, old) in enumerate(zip(a, b, strict=True), 1):
        if any(new[k] != old[k] for k in ("t", "members", "roots", "pool")):
            raise ValueError("not a common decision prefix")
        if new["picks"] == old["picks"]:
            continue
        delta = sum(new["rows"]) - sum(old["rows"])
        if delta:
            kind = "more" if delta > 0 else "less"
        elif new["rows"] != old["rows"] and new["cost"] == old["cost"]:
            kind = "transfer"
        else:
            kind = "replace"
        return dict(kind=kind, step=step, old=old, new=new, cross=old["P"] != new["P"])
    return dict(kind="same")
