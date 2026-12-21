"""One tree call per batch, independent full-context causal calls for every reference row."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
from . import backend as b
from .structure import check
from .work import DATA, E12, CODES, dump, read, save, member, sha
from .live import run
from experiments.E012.codec import unpack


def serial(net, x):
    import torch

    return net(input_ids=torch.tensor([x]), use_cache=False).logits[0, -1, :50277]


def summary(y):
    i = int(y.argmax())
    hi = y.topk(2).values
    return i, float(hi[0]) - float(hi[1])


def complete():
    members = []
    for r in read(E12 / "trace/trees.jsonl.gz"):
        paths = [q["branch"] + [e["id"]] for q in r["queries"] for e in q["edges"]]
        members.append(member(r["id"], r["prefix"], paths))
    for j in range(12):
        for k in range(0, 32, 2):
            yield dict(
                case="full",
                step=j * 16 + k // 2 + 1,
                members=[members[k * 12 + j], members[(k + 1) * 12 + j]],
            )


def controls(net):
    import torch

    a = [11, 12, 13]
    paths = [[31], [17], [17, 23]]
    m = [dict(x=a, paths=paths), dict(x=[101, 102], paths=[[17]])]
    base = b.inputs(m)

    def call(r):
        out, _ = b.forward(net, r)
        return [out[i, t["rows"], :50277] for i, t in enumerate(r)]

    true = call(base)
    report = {}
    for change in (
        "tri",
        "flat",
        "cross",
        "pad",
        "root",
        "child",
        "sibling",
        "foreign",
        "topology",
        "alone",
        "pad_id",
    ):
        r = deepcopy(base)
        if change == "tri":
            r[0]["see"] = [list(range(i + 1)) for i in range(6)]
        if change == "flat":
            r[0]["pos"] = list(range(6))
        if change == "cross":
            r[0]["ids"][0] = r[1]["ids"][0]
        if change == "pad":
            r[1]["see"][1].append(5)
        if change == "root":
            r[0]["rows"][0] = 1
        if change == "child":
            r[0]["rows"][0] = 4
        if change == "sibling":
            r[0]["ids"][3] = 42
        if change == "foreign":
            r[1]["ids"][0] = 42
        if change == "pad_id":
            r[1]["ids"][-1] = 42
        if change == "topology":
            r[0] = b.layout(a, [[17], [17, 23], [31]])
        if change == "alone":
            r = r[:1]
        caught = False
        for item, rec in zip(m, r):
            try:
                check(item["x"], item["paths"], rec)
            except ValueError:
                caught = True
        new = call(r)
        if change == "topology":
            new[0] = new[0][[0, 3, 1, 2]]
        effects = []
        for i, t in enumerate(new):
            for j, y in enumerate(t):
                effects.append(
                    [i, j, float((y - true[i][j]).abs().max()), int(true[i][j].argmax()), int(y.argmax())]
                )
        failures = []
        if change in ("tri", "flat", "cross", "pad", "root", "child"):
            assert caught and max(x[2] for x in effects) > 0
        else:
            for i, j, err, old, nxt in effects:
                if (change == "sibling" and (i, j) == (0, 1)) or (change == "foreign" and i == 1):
                    continue
                if old != nxt or err > 1e-3:
                    failures.append([i, j, old, nxt, err])
        report[change] = dict(rows=effects, structural=caught, failed=failures)
    return report


def audit(dest):
    torch, draft, net = b.load()
    from .work import extract

    work = read(DATA / "work.jsonl.gz")
    assert work == list(extract())
    counter = Counter()

    def count(key):
        def hook(*_):
            counter[key] += 1

        return hook

    hd = draft.register_forward_hook(count("draft"))
    ht = net.register_forward_hook(count("target"))
    truth = {t["id"]: t["tokens"] for t in read(E12 / "trace/targets.jsonl.gz")}
    rows = []
    pairs = []
    cases = {}
    stats = Counter()
    sources = {}
    top_errors = []
    drafts = []
    verdicts = []
    with torch.inference_mode():
        for kind, groups in [("full", complete()), ("work", work)]:
            for record in groups:
                key = [kind, record["case"], record["step"]]
                batch = record["members"]
                layouts = b.inputs(batch)
                for m, r in zip(batch, layouts, strict=True):
                    check(m["x"], m["paths"], r)
                before = counter["target"]
                logits, _ = b.forward(net, layouts)
                assert counter["target"] == before + 1 and torch.isfinite(logits).all()
                stats[kind + "_batch"] += 1
                if kind == "work" and record["policy"] != "ar_single":
                    pools, meta = b.draft(draft, batch)
                    for m, pool in zip(batch, pools, strict=True):
                        if sorted(pool) != sorted(m["pool"]):
                            drafts.append(
                                dict(
                                    key=key,
                                    who=m["id"],
                                    prefix=m["prefix"],
                                    actual=pool,
                                    expected=m["pool"],
                                )
                            )
                    stats["D_batches"] += 1
                    stats["D2_calls"] += meta["d2"]["calls"]
                for i, (m, r) in enumerate(zip(batch, layouts, strict=True)):
                    who = m["id"]
                    pre = m["prefix"]
                    y = truth[who]
                    preds = []
                    for path, idx in zip([[]] + m["paths"], r["rows"], strict=True):
                        ref = serial(net, m["x"] + path)
                        actual = logits[i, idx, :50277]
                        ai, am = summary(actual)
                        si, sm = summary(ref)
                        err = float((actual - ref).abs().max())
                        rel = err / max(1.0, float(ref.abs().max()))
                        z = len(pre) + len(path)
                        frozen = y[z] if z < len(y) and pre + path == y[:z] else None
                        result = [*key, who, len(pre), path, idx, ai, si, am, sm, err, rel, frozen]
                        if ai != si and not stats["flip_seen"]:
                            dump(dest / "first-flip.json", dict(row=result, batch=batch))
                        stats["flip_seen"] += ai != si
                        rows.append(result)
                        sources[len(rows) - 1] = (batch, i, idx, path)
                        stats[kind + "_rows"] += 1
                        stats[kind + "_on_path"] += frozen is not None
                        if ai != si or not (err <= 0.001 and rel <= 0.0001) or frozen not in (None, si):
                            top_errors.append(result)
                            if len(top_errors) == 1:
                                dump(dest / "first-error.json", dict(row=result, batch=batch))
                        preds.append(ai)
                    delivery, n, why = b.descend(m["paths"], preds, 12 - len(pre))
                    if kind == "work":
                        stop = (
                            "eos" if delivery[-1] == 0 else "limit" if len(pre + delivery) == 12 else None
                        )
                        if (delivery, n, why, stop) != (
                            m["delivered"],
                            m["accepted"],
                            m["reason"],
                            m["stop"],
                        ):
                            verdicts.append(dict(key=key, m=m, tokens=delivery, n=n, why=why))
                        stream = cases.setdefault((record["case"], who), [])
                        stats["wrong_root"] += stream != pre
                        stream.extend(delivery)
                        stats[why] += 1
                        stats["accepted"] += n
                        stats["stops"] += stop is not None
            save(dest / (kind + ".jsonl.gz"), [r for r in rows if r[0] == kind])
        assert len(cases) == 160
        stats["wrong_outputs"] = sum(tokens != truth[who] for (_, who), tokens in cases.items())
        stats["wrong_verdicts"] = len(verdicts)
        stats["D_changed"] = len(drafts)
        stats["D_path_changed"] = sum(
            sorted(p for p, q in r["actual"]) != sorted(p for p, q in r["expected"]) for r in drafts
        )
        dump(dest / "differences.json", dict(drafts=drafts, verdicts=verdicts))
        stats["flips"] = sum(x[7] != x[8] for x in rows)
        stats["frozen_flips"] = sum(x[13] not in (None, x[8]) for x in rows)
        stats["alerts"] = len(top_errors)
        stats["max_abs"] = max(x[11] for x in rows)
        stats["max_relative"] = max(x[12] for x in rows)
        stats["min_margin"] = min(x[10] for x in rows)
        results = controls(net)
        dump(dest / "controls.json", results)
        stats["control_alerts"] = sum(len(r["failed"]) for r in results.values())
        for flow in ["S02", "S03"]:
            before = counter.copy()
            events = run(flow, draft, net)
            count_live = counter - before
            save(dest / (flow + ".jsonl.gz"), events)
            assert count_live["target"] == sum(
                e["event"] == "start" and e["stage"] == "V" for e in events
            )
            greedy = {}
            for c in "ABCD":
                who = flow + c
                seq = []
                for j in range(12):
                    seq.append(int(serial(net, CODES[who]["ids"] + seq).argmax()))
                    if not seq[-1]:
                        break
                greedy[who] = seq
            result = {e["request_id"]: unpack(e["prefix"]) for e in events if e["event"] == "stop"}
            assert result == greedy
            pairs.append(dict(flow=flow, calls=count_live, ar=greedy, events=len(events)))
        ht.remove()
        hd.remove()
        # Promote the same frozen FP32 weights, no fitting or replacement.
        interesting = sorted(
            {
                0,
                max(range(len(rows)), key=lambda j: rows[j][11]),
                min(range(len(rows)), key=lambda j: rows[j][10]),
            }
            | {j for j, x in enumerate(rows) if x[7] != x[8]}
        )
        probe = []
        for n in interesting:
            batch, i, idx, path = sources[n]
            seq = batch[i]["x"] + path
            width = max(len(z["x"]) + len(z["paths"]) for z in batch)
            same = net(
                input_ids=torch.tensor([seq + [0] * (width - len(seq))] * len(batch)), use_cache=False
            ).logits[i, len(seq) - 1, :50277]
            mat, _ = b.forward(net, b.inputs(batch))
            y = mat[i, idx, :50277]
            probe.append(dict(padded_causal=summary(same), padded_error=float((same - y).abs().max())))
        net.double()
        from .precision import identity
        dump(dest / "probe-context.json", [identity(sources[n][0]) for n in interesting])
        checks = []
        for n in interesting:
            batch, i, idx, path = sources[n]
            matrix, _ = b.forward(net, b.inputs(batch))
            y = serial(net, batch[i]["x"] + path)
            checks.append(
                dict(
                    **probe[len(checks)],
                    row=rows[n],
                    tree64=summary(matrix[i, idx, :50277]),
                    high_precision=summary(y),
                    max_abs=float((matrix[i, idx, :50277] - y).abs().max()),
                )
            )
        dump(
            dest / "model.json",
            dict(
                stats=stats,
                live=pairs,
                fp64=checks,
                calls=counter,
                work_sha256=sha(DATA / "work.jsonl.gz"),
            ),
        )
        print(stats, counter)
        if top_errors or drafts or verdicts or stats["control_alerts"]:
            dump(
                dest / "suspended.json",
                dict(
                    universal_equality=False,
                    alerts=len(top_errors),
                    draft_differences=len(drafts),
                    verdict_differences=len(verdicts),
                ),
            )
            print("Universal equality suspended. See first-error, first-flip, differences, model.")


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir()
    try:
        audit(dest)
    except Exception as e:
        dump(dest / "failure.json", dict(error=str(e)))
        raise
