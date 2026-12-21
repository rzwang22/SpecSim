"""Fixed prices always enter simulation before admission. Vary no policy or tree."""

from itertools import groupby
from pathlib import Path
import json, sys
from experiments.E012.matrix import configs, TRACE
from experiments.E012.codec import canonical, unpack
from specsim.forest_plan import normalize, plans
from specsim.online import simulate
from specsim.forest_replay import replay
from .work import BASE, DATA, FLOWS, dump, save, read, sha

PLAN = json.loads((BASE / "plan.json").read_bytes())
T = "deadline_tree"
POLICIES = ("ar_single", "fill", "cap1", "root_only", "efficiency", "tree_guard", T)


def design(d, v, scale=1, first=7, goals=("tiered",), flows=FLOWS):
    cases = []
    for f, doc in configs(TRACE, "prob"):
        if f not in flows:
            continue
        c = doc["cases"][0]
        for r in c["requests"]:
            r["arrival_us"] *= scale
        terms = c["objectives"]
        terms["tiered"][f + "A"]["first_budget_us"] = first
        for g in terms.values():
            for z in g.values():
                for k in z:
                    z[k] *= scale
        c.update(
            models=[dict(id="fixed", kind="fixed", us=v)],
            d=d,
            policies=list(POLICIES[3:]),
            rules=["deadline", "fill"],
            fixed=["ar_single"],
            objectives={k: terms[k] for k in goals},
        )
        cases.append(c)
    return dict(version=4, cases=cases)


def profile(t):
    if t["rule"] == "deadline":
        return t["policy"]
    if t["policy"] == "ar_single":
        return "fill" if t["rule"] == "fill" else "cap1"


def evaluate(d, v, scale=1, first=7, flows=FLOWS):
    doc = design(d, v, scale, first, flows=flows)
    result = {}
    for t, kw in plans(normalize(canonical(doc))):
        name = profile(t)
        if name:
            log = simulate(**kw)
            rows = replay(log)
            result.setdefault(t["flow"], {})[name] = [
                r["request_id"] for r in rows["slo_requests"] if r["prefix_ok"]
            ]
    return result


def anchor(result):
    return [
        *[sum(len(a[k]) for a in result.values()) for k in (T, "efficiency", "tree_guard", "ar_single")],
        [f for f, a in result.items() if len(a[T]) > max(len(a[k]) for k in POLICIES if k != T)],
    ]


def grid(d, v, scale, first, goals, path, flows=FLOWS):
    from specsim.e011 import run

    doc = design(d, v, scale, first, goals, flows)
    path.mkdir()
    cfg = path / "input.json"
    cfg.write_text(canonical(doc) + "\n")
    raw = path / "raw"
    run(cfg, raw)
    records = []
    signatures = []
    samples = []
    truth = {t["id"]: t["tokens"] for t in read(TRACE / "targets.jsonl.gz")}
    tags = {t["case_id"]: t for t, _ in plans(normalize(cfg.read_bytes()))}
    with (raw / "events.jsonl").open() as f:
        for cid, events in groupby(map(json.loads, f), lambda e: e["case_id"]):
            t = tags.pop(cid)
            pol = profile(t)
            log = list(events)
            if not pol:
                continue
            rows = replay(log)
            summary = rows["summary"][0]
            ok = sorted(r["request_id"] for r in rows["slo_requests"] if r["prefix_ok"])
            late = {
                r["request_id"]: r["first_late_j"] for r in rows["slo_requests"] if not r["prefix_ok"]
            }
            assert len(rows["requests"]) == 4
            latency = []
            for r in rows["requests"]:
                assert unpack(r["output"]) == truth[r["request_id"]] and r["stop_reason"] == "limit"
                latency.append(r["e2e_us"])
            name = t["flow"]
            sr = dict(
                flow=name,
                goal=t["objective"],
                policy=pol,
                ok=ok,
                late=late,
                mean=sum(latency) / 4,
                worst=max(latency),
                drain=summary["drain_us"],
                accepted=summary["accepted"],
                D=summary["D_calls"],
                V=summary["V_calls"],
                cost=summary["D_busy_us"] + summary["V_busy_us"],
            )
            assert sr["cost"] == sr["D"] * d + sr["V"] * v
            records.append(sr)
            sig = []
            for e in log:
                if e["event"] in ("admit", "commit", "start", "target_read", "stop"):
                    sig.append(
                        [
                            e["event"],
                            e.get("request_id"),
                            e.get("members"),
                            e.get("inputs"),
                            e.get("prefix"),
                            e.get("token"),
                            divmod(e["t_us"], scale),
                        ]
                    )
            sig.append([(r["request_id"], r["j"], bool(r["late_us"])) for r in rows["slo_tokens"]])
            signatures.append(sig)
            if name in ("S02", "S03") and pol == T:
                first_events = [e for e in log if e["step"] == 1]
                nxt = next((e for e in log if e["step"] == 2 and e["event"] == "start"), None)
                samples.append(dict(case=cid, round=first_events, next=nxt, late=late))
    assert not tags
    for r in records:
        g = {x["policy"]: x["ok"] for x in records if (x["goal"], x["flow"]) == (r["goal"], r["flow"])}
        assert set(g) == set(POLICIES)
        r["win"] = all(len(r["ok"]) > len(ids) for k, ids in g.items() if k != r["policy"])
        r["vs"] = {
            k: [sorted(set(r["ok"]) - set(ids)), sorted(set(ids) - set(r["ok"]))]
            for k, ids in g.items()
            if k != r["policy"]
        }
    meta = json.loads((raw / "manifest.json").read_bytes())
    record = {k: meta[k] for k in ("input_sha256", "sha256", "events", "registrations", "trials")}
    from hashlib import sha256

    record.update(
        d=d,
        v=v,
        scale=scale,
        first=first,
        action_sha256=sha256(canonical(signatures).encode()).hexdigest(),
    )
    return records, record, samples


def execute(path, grids, flows=FLOWS):
    path.mkdir()
    all_records = []
    books = {}
    samples = []
    for key, (d, v, unit, first, goals) in grids.items():
        rows, rec, ex = grid(d, v, unit, first, goals, path / key, flows)
        books[key] = rec
        all_records.extend(dict(grid=key, **r) for r in rows)
        samples.extend(dict(grid=key, **s) for s in ex)
    save(path / "scenarios.jsonl.gz", all_records)
    dump(path / "ledgers.json", books)
    save(path / "samples.jsonl.gz", samples)
    return all_records, books


def c1(path):
    grids = {f"{d}-{v}": (d, v, 1, 7, ["tiered"]) for d, v in PLAN["anchors"]}
    grids.update(
        {f"{d}-{v}-scaled": (d * 1000, v * 1000, 1000, 7, ["tiered"]) for d, v in PLAN["anchors"]}
    )
    grids["3-5-F8"] = (3, 5, 1, 8, ["tiered"])
    rows, books = execute(path, grids)
    for key in grids:
        take = [x for x in rows if x["grid"] == key]
        if key.endswith("-scaled"):
            assert books[key]["action_sha256"] == books[key[:-7]]["action_sha256"]
        else:
            print(key, anchor({f: {x["policy"]: x["ok"] for x in take if x["flow"] == f} for f in FLOWS}))
    print("Scale checks passed")


if __name__ == "__main__":
    c1(Path(sys.argv[1]))
