"""Post-execution summaries from real calls. No model code and no feedback to policies."""

from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

from .codec import canonical, unpack
from .matrix import TRACE, variants, read
from .compare import actions, rows, logs, divergence

BANDS = (0, 100, 300, 600, 900)
AR = "ar_single"
NEW = "deadline_tree"


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def write(path, items):
    with path.open("xb") as raw:
        if path.suffix == ".gz":
            dest = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0)
        else:
            dest = raw
        with io.TextIOWrapper(dest, encoding="utf8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(items[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(items)


def bucket(table, group, d, q, hit):
    j = max(v for v in BANDS if v <= q)
    table[group, d, j].update(count=1, score=q, hits=int(hit))


def acquisition(out, trace, bins):
    targets = {r["id"]: r for r in read(trace, "targets")}
    codes = json.loads((Path(__file__).with_name("codes.json")).read_bytes())["prompts"]
    people = {}
    for who, t in targets.items():
        people[who] = dict(
            id=who,
            prompt_len=len(codes[who]["ids"]),
            stop=t["stop"],
            roots=len(t["tokens"]),
            nodes=0,
            target_eos=int(t["stop"] == "eos"),
            draft_eos=0,
            zero=0,
            zero_roots=0,
            opened=0,
            tied_roots=0,
            sibling_ties=0,
            top1=0,
            top2=0,
            two_children=0,
            dual_continuations=0,
            masked_target=sum(x["raw"] >= 50277 for x in t["steps"]),
            masked_draft=0,
            vocab_mismatches=0,
        )
    evidence = {}
    for r in read(trace, "trees"):
        who = r["id"]
        c = len(r["prefix"])
        suffix = targets[who]["tokens"][c:]
        x = people[who]
        (primary,) = [x for x in r["queries"] if x["branch"] == []]
        first = sorted(primary["edges"], key=lambda e: (-e["logit"], e["id"]))
        if [e["rank"] for e in first]!=[1,2] or len({e["id"]for e in first})!=2:
            raise ValueError("invalid published rank")
        x["two_children"] += len(first) == 2
        x["dual_continuations"] += len(r["queries"]) == 3
        x["sibling_ties"] += first[0]["q"] == first[1]["q"]
        x["top1"] += first[0]["id"] == suffix[0]
        x["top2"] += any(e["id"] == suffix[0] for e in first)
        scores = []
        opened = False
        for query in r["queries"]:
            x["masked_draft"] += any(t >= 50277 for t in query["raw"])
            for e in query["edges"]:
                p = query["branch"] + [e["id"]]
                d, q = len(p), e["q"]
                hit = p == suffix[:d]
                x["nodes"] += 1
                x["draft_eos"] += p[-1] == 0
                x["zero"] += not q
                scores.append(q)
                bucket(bins, "raw", d, q, hit)
                if c + d < 12 and 0 not in p:
                    if q:
                        bucket(bins, "eligible", d, q, hit)
                    else:
                        opened = True
                label = (
                    "high_miss"
                    if q >= 600 and not hit
                    else "sibling_hit"
                    if d == 1 and hit and e["rank"] == 2
                    else None
                )
                if label and label not in evidence:
                    evidence[label] = dict(
                        id=who, prefix=r["prefix"], relative=p, q=q, rank=e["rank"], target=suffix[:d]
                    )
        x["opened"] += opened
        x["zero_roots"] += 0 in scores
        x["tied_roots"] += len(set(scores)) < len(scores)
    write(out / "coverage.csv", list(people.values()))
    (out / "examples.json").write_text(canonical(evidence) + "\n")
    return {k: t["tokens"] for k, t in targets.items()}


def compare(left, right, label, proofs):
    x, y = left["run"], right["run"]
    key = (x["flow"], x["model"], x["objective"])
    assert key == (y["flow"], y["model"], y["objective"])
    assert left["outputs"] == right["outputs"] and x["eligible"] == y["eligible"] == "4"
    saved = sorted(left["ok"] - right["ok"])
    lost = sorted(right["ok"] - left["ok"])
    delta = int(x["passed"]) - int(y["passed"])
    assert len(saved) - len(lost) == delta
    base = dict(
        flow=key[0],
        model=key[1],
        objective=key[2],
        rule=x["rule"],
        selector=x["policy"],
        contrast=label,
        case_id=x["case_id"],
        reference=y["case_id"],
        variant=x["study"],
        ref_variant=y["study"],
    )
    change = {}
    if x["policy"] != AR and y["policy"] != AR and x["rule"] == y["rule"]:
        change = divergence(left["actions"], right["actions"])
        if change["kind"] != "same":
            proofs.append(dict(base, **change))
    n, o = change.get("new", {}), change.get("old", {})
    keys = (
        "D_calls X_calls V_calls Y_calls D_busy_us X_busy_us V_busy_us Y_busy_us L P H fallback drain_us"
    )
    same = all(x[k] == y[k] for k in keys.split())
    return dict(
        base,
        passed=x["passed"],
        ref_passed=y["passed"],
        delta=delta,
        rescued=canonical(saved),
        lost=canonical(lost),
        kind=change.get("kind", ""),
        step=change.get("step", ""),
        cross=change.get("cross", ""),
        prior_rows=canonical(o.get("rows", [])),
        new_rows=canonical(n.get("rows", [])),
        first_accepted_delta=n["accepted"] - o["accepted"] if n else "",
        equal_bill=int(same),
        accepted_delta=int(x["accepted"]) - int(y["accepted"]),
        delta_L=int(x["L"]) - int(y["L"]),
        delta_P=int(x["P"]) - int(y["P"]),
        drain_delta=int(x["drain_us"]) - int(y["drain_us"]),
    )


def extract(raw, truth, bins, sample, flow, variant, ar_digest):
    trials = {}
    ok, outputs = defaultdict(set), defaultdict(dict)
    times = defaultdict(dict)
    for r in rows(raw, "slo_requests"):
        if r["prefix_ok"] == "True":
            ok[r["case_id"]].add(r["request_id"])
        times[r["case_id"]][r["request_id"]] = r
    for r in rows(raw, "requests"):
        rid, key = r["request_id"], r["case_id"]
        y = unpack(r["output"])
        if y != truth[rid] or r["stop_reason"] != ("eos" if y[-1] == 0 else "limit"):
            raise ValueError((key, rid, "private output"))
        outputs[key][rid] = (y, r["stop_reason"])
        if variant == "prob" or AR not in key:
            t = times[key][rid]
            sample["requests"].append(
                dict(
                    variant=variant,
                    **{
                        k: r[k]
                        for k in (
                            "case_id",
                            "request_id",
                            "arrival_us",
                            "admit_us",
                            "wait_us",
                            "first_commit_us",
                            "stop_us",
                            "ttft_decode_us",
                            "tpot_decode_us",
                            "e2e_us",
                            "accepted",
                            "stop_reason",
                        )
                    },
                    prefix_ok=t["prefix_ok"],
                    first_late_j=t["first_late_j"],
                    tokens=canonical(y),
                )
            )
    flags = defaultdict(Counter)
    for r in rows(raw, "steps"):
        c = flags[r["case_id"]]
        c.update(single_steps=int(r["n"] == "1"), fallback=int(r["V_fallback"] == "True"))
    for r in rows(raw, "decisions"):
        c = flags[r["case_id"]]
        c.update(
            first_batch=int(r["a"]) if r["decision_id"] == "1" else 0,
            refills=int(r["a"]) if r["decision_id"] != "1" else 0,
        )
    for r in rows(raw, "candidates"):
        key, root = r["case_id"], r["root"]
        path = unpack(r["path"])
        hit = truth[r["request_id"]][: len(path)] == path
        if int(r["accepted"]) != hit * int(r["selected"]):
            raise ValueError((key, r["producer"], "mismatched accepted path"))
        if len(path) == 12:
            flags[key]["terminal_pool"] += 1
            flags[key]["terminal_selected"] += int(r["selected"])
        if int(r["selected"]):
            bucket(bins, "selected_" + variant, len(path) - len(root), int(r["score"]), hit)
    for r in rows(raw, "runs"):
        key = r["case_id"]
        assert len(outputs[key]) == 4 and r["complete"] == "True" and int(r["passed"]) == len(ok[key])
        if variant != "prob" and r["policy"] == AR:
            continue
        extra = {
            k: flags[key][k]
            for k in "single_steps fallback first_batch refills terminal_pool terminal_selected".split()
        }
        run = dict(r, **extra, ok=canonical(sorted(ok[key])))
        sample["runs"].append(run)
        trials[key] = dict(run=run, ok=ok[key], outputs=outputs[key])
    for key, events in logs(raw):
        if AR in key:
            digest = sha256(canonical(events).encode()).hexdigest()
            if variant == "prob":
                ar_digest[key] = digest
            elif ar_digest[key] != digest:
                raise ValueError("AR control drift")
        else:
            trials[key]["actions"] = actions(events)
    if variant == "prob":
        for name in ("fixed", "interaction", "pairs"):
            sample[name].extend(rows(raw, name))
    return trials


def measure(directory, out):
    out.mkdir()
    bins = defaultdict(Counter)
    truth = acquisition(out, TRACE, bins)
    sample = defaultdict(list)
    proofs, ledger, ar = [], {}, {}
    for flow in [f"S{i:02}" for i in range(1, 9)]:
        for variant in variants(TRACE):
            path = directory / variant / flow
            raw = path / "raw"
            meta = json.loads((raw / "manifest.json").read_bytes())
            info = {
                k: v
                for k, v in meta.items()
                if k
                not in "python pythonhashseed code_sha dirty dependencies selection_wall_ns simulation_wall_ns".split()
            }
            assert sha(path / "input.json") == info["input_sha256"]
            ledger[variant + "/" + flow] = info
            found = extract(raw, truth, bins, sample, flow, variant, ar)
            if variant == "prob":
                base = found
                index = {}
                for x in base.values():
                    r = x["run"]
                    index[r["model"], r["objective"], r["policy"], r["rule"]] = x
                assert len(index) == len(found) == 96
                for (model, goal, p, rule), item in index.items():
                    if p != NEW or rule == "cap":
                        continue

                    def get(policy, action=rule):
                        return index[model, goal, policy, action]

                    for label in ("root_only", "trim", "efficiency", "tree_rate", "tree_guard", AR):
                        sample["contrasts"].append(compare(item, get(label), label, proofs))
                    for act in ("fill", "cap"):
                        sample["contrasts"].append(compare(item, get(AR, act), "ar_" + act, proofs))
                    sample["contrasts"].append(
                        compare(get("tree_guard"), get("tree_rate"), "guard-rate", proofs)
                    )
                    sample["contrasts"].append(
                        compare(get("tree_rate"), get("efficiency"), "rate-eff", proofs)
                    )
            else:
                assert len(found) == 12
                for key, x in found.items():
                    sample["scores"].append(compare(x, base[key], variant, proofs))
                    if variant == "positive":
                        sample["scores"].append(compare(ranked[key], x, "rank-positive", proofs))
                if variant == "rank":
                    ranked = found
    for name, items in sample.items():
        write(
            out
            / (
                name
                + ".csv"
                + (".gz" if name in ("requests", "runs", "pairs", "contrasts", "scores") else "")
            ),
            items,
        )
    for kind in ("raw", "eligible", *("selected_" + v for v in variants(TRACE))):
        for depth in (1, 2):
            for b in BANDS:
                bins[kind, depth, b]
    write(
        out / "bands.csv",
        [
            dict(
                pool=k,
                depth=d,
                lower=b,
                count=c["count"],
                hits=c["hits"],
                sum_q=c["score"],
                mean_q=c["score"] / c["count"] if c["count"] else "",
                hit_rate=c["hits"] / c["count"] if c["count"] else "",
            )
            for (k, d, b), c in sorted(bins.items())
        ],
    )
    (out / "ledger.json").write_text(json.dumps(ledger, sort_keys=True, indent=2) + "\n")
    with (out / "first.jsonl.gz").open("xb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as z:
            for p in proofs:
                z.write((canonical(p) + "\n").encode())
    print({k: len(v) for k, v in sample.items()}, len(proofs), "first divergences")


if __name__ == "__main__":
    measure(*map(Path, sys.argv[1:]))
