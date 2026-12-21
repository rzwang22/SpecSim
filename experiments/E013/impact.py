"""Disjoint numerical, candidate and execution differences. No inference from hashes."""

from collections import defaultdict
from itertools import zip_longest
import json


def delta(layers, name, key, a, b):
    slot = layers.setdefault(name, dict(count=0, first=None))
    if a != b:
        slot["count"] += 1
        if not slot["first"]:
            slot["first"] = dict(key=key, old=a, new=b)


def traces(read, old, new):
    def index(path):
        data = {}
        for t in read(path, "targets"):
            for j, (token, step, m) in enumerate(zip(t["tokens"], t["steps"], t["margins"], strict=True)):
                data[t["id"], j, (), -1] = dict(target=token, margin=[step["margin"], m])
        for r in read(path, "trees"):
            for q in r["queries"]:
                base = (r["id"], len(r["prefix"]), tuple(q["branch"]))
                data[base + (0,)] = dict(margin=[q["margin"], q["boundary"]], prefix=r["prefix"])
                for e in q["edges"]:
                    data[base + (e["rank"],)] = dict(
                        edge=e["id"],
                        rank=[e["id"], e["rank"]],
                        u=e["u"],
                        q=e["q"],
                        zero=e["q"] == 0,
                        numeric=[e["logit"], e["p"]],
                    )
        return data

    left, right = map(index, (old, new))
    affected = set()
    layers = {}
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key, {}), right.get(key, {})
        if a != b:
            affected.add(key[0])
        for k in sorted(a.keys() | b.keys()):
            delta(layers, k, key, a.get(k), b.get(k))
    return dict(affected=sorted(affected), layers=layers)


def compare(old, new, flows=None, policies=None):
    from experiments.E012.matrix import configs, variants
    from specsim.forest_plan import normalize, plans
    from specsim.online import simulate
    from specsim.forest_replay import replay

    def each(p):
        for mode in variants(p):
            for flow, cfg in configs(p, mode):
                if flows and flow not in flows:
                    continue
                for tag, kw in plans(normalize(json.dumps(cfg))):
                    if policies and tag["policy"] not in policies:
                        continue
                    events = simulate(**kw)
                    data = replay(events)
                    yield (
                        (mode, tag["case_id"]),
                        dict(
                            actions=[
                                (e["members"], [a["paths"] for a in e["inputs"]])
                                for e in events
                                if e["event"] == "start" and e["stage"] == "V"
                            ],
                            deliveries=[
                                (e["request_id"], e["prefix"], e["t_us"])
                                for e in events
                                if e["event"] == "commit"
                            ],
                            slo=[sorted(r["request_id"] for r in data["slo_requests"] if r["prefix_ok"])],
                        ),
                    )

    a, b = dict(each(old)), dict(each(new))
    result = {k: dict(count=0, first=None) for k in ("actions", "deliveries", "slo")}
    for key in sorted(a.keys() | b.keys()):
        for k in result:
            for j, (x, y) in enumerate(zip_longest(a.get(key, {}).get(k, []), b.get(key, {}).get(k, []))):
                delta(result, k, (*key, j), x, y)
    return result
