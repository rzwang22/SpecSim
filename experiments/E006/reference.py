"""Offline input-only derivation for finite single-batch trials. Standard library only."""
from collections import defaultdict, deque
from heapq import merge
from itertools import islice
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from e005_reference import EOS, Tree, decide, match, published
from experiments.E006.work_ids import check_work_ids


def rates(model):
    kind = model["kind"]
    data = dict(kind=kind, unit="us", version=1)
    if kind == "fixed":
        return dict(data, us=model.get("us", 5))
    data.update(a=model.get("a", 1), b=model.get("b", 2))
    if kind == "bucket":
        data.update(buckets=model.get("buckets", [1, 2, 4, 8]),
                    fallback_us=model.get("fallback_us", 3))
    return data


def cost(rate, counts):
    """Round up by scanning the discrete shapes. No scheduling or target information."""
    logical = sum(counts)
    bucket = next((p for p in rate.get("buckets", []) if p >= logical), None)
    fallback = rate["kind"] == "bucket" and bucket is None
    physical = bucket or logical
    base = rate["us"] if rate["kind"] == "fixed" else rate["a"]
    variable = rate.get("b", 0) * physical
    extra = rate["fallback_us"] if fallback else 0
    return dict(n=len(counts), member_rows=counts, L=logical, P=physical, H=physical-logical,
                method="exact" if fallback else rate["kind"], bucket=bucket, fallback=fallback,
                base_us=base, rows_us=variable, penalty_us=extra, duration_us=base+variable+extra,
                tariff=rate)


def proposal(spec, root):
    method = spec.get("method", "step")
    depth = min(spec.get("depth", 1), spec["limit"] - len(root))
    item = dict(spec, method=method, depth=depth, drafts=spec.get("drafts", {}),
                scores=spec.get("scores", {}))
    if method in ("tree", "block", "step"):
        if method == "step":
            item["method"] = "block"
        return published(item, root)
    if method == "modulo":
        text = ("a", "bc", "")[len(root) % 3]
    elif method == "ngram":
        history = spec.get("prompt", "") + root
        occurrences = [i for i in range(len(history)-4) if history[i:i+2] == history[-2:]]
        text = history[occurrences[-1]+2:-2][:3] if occurrences else ""
    else:
        raise ValueError("unknown input source")
    part, eos, _ = text[:depth].partition(EOS)
    paths = [root + text[:i] for i in range(1, len(part + eos) + 1)]
    return published(dict(item, method="tree", drafts={root: paths}), root)


def prefix_decision(trees, budget, policy):
    """Input-only reconstruction by merging legal one-request sequences.

    Path mass cannot increase along an edge. A parent therefore sorts
    before its children, even on ties because it is a strict string prefix.
    Local caps and global row limits can both truncate this order safely.
    Count each validated candidate and each visited allocation prefix once.
    """
    if policy not in ("global", "round_robin", "progress"):
        raise ValueError("unknown input oracle policy")
    if type(budget) is not int or budget < len(trees):
        raise ValueError("insufficient root rows")
    counts = dict(candidates=0, prefixes=1)
    queues = []
    for i, tree in enumerate(trees):
        if type(tree.cap) is not int or tree.cap < 1:
            raise ValueError("invalid request cap")
        children = defaultdict(int)
        order = []
        for path, score in tree.scores.items():
            counts["candidates"] += 1
            if (type(score) is not int or not 0 <= score <= 1000
                    or not isinstance(path, str) or not path.startswith(tree.root)
                    or path == tree.root or EOS in path[:-1]):
                raise ValueError("invalid input path or mass")
            parent = path[:-1]
            children[parent] += score
            if score:
                order.append((-score, i, path))
        for parent, mass in children.items():
            if mass > (1000 if parent == tree.root else tree.scores.get(parent, -1)):
                raise ValueError("missing parent or excess child mass")
        queues.append(deque(sorted(order)[:tree.cap-1]))

    def itinerary():
        if policy == "round_robin":
            active = deque(q for q in queues if q)
            while active:
                queue = active.popleft()
                yield queue.popleft(), 2
                if queue:
                    active.append(queue)
            return
        if policy == "progress":
            for i in sorted(range(len(trees)), key=lambda j: -trees[j].goal):
                need = trees[i].goal
                for _ in range(min(trees[i].phase_cap, len(queues[i]))):
                    if need <= 0:
                        break
                    item = queues[i].popleft()
                    need += item[0]
                    yield item, 1
        for item in merge(*queues):
            yield item, 2

    picks = []
    for (_, i, path), phase in islice(itinerary(), min(counts["candidates"], budget - len(trees))):
        picks.append((trees[i].rid, path, phase))
        counts["prefixes"] += 1
    return picks, counts


def reference(case, policy, budget, rate, *, prefix_rule=None, online=False, admission=None):
    """Compute checkpoints from FIFO slots, legal prefixes and interval sums."""
    rate = rates(rate)
    d, x, y = case.get("d", 2), case.get("x", 0), case.get("y", 0)
    ar = policy == "ar_single"
    specs = {s["id"]: s for s in case["requests"]}
    rows, waiting = {}, deque()
    slots = [None] * case.get("m", 1)
    works, shapes, records, search = [], [], defaultdict(list), []
    rounds = {r: 0 for r in specs}
    now = 0
    covered = True
    for rid, spec in specs.items():
        n = spec["limit"]
        at = spec["arrival_us"] if online else 0
        rows[rid] = dict(request_id=rid, limit=n, arrival_us=at, admit_us=None, wait_us=None,
                         batch=None, slot=None, first_commit_us=None, last_commit_us=None,
                         stop_us=None if n else at, stop_reason=None if n else "limit", output="",
                         accepted=0, gap_offset=None)
        if n:
            waiting.append(rid)
    for step in range(1, 1 + sum(s["limit"] for s in specs.values())):
        if online and waiting and not any(slots):
            now = max(now, rows[waiting[0]]["arrival_us"])
        free = slots.count(None)
        if admission is not None and (waiting or any(slots)):
            arrived = [r for r in waiting if rows[r]["arrival_us"] <= now]
            # Input-derived counts, before any work in this round.
            present = [r for r in slots if r is not None]
            free = admission(step, now, slots.copy(), arrived,
                             committed={r: len(rows[r]["output"]) for r in present})
        for slot, rid in enumerate(slots):
            if free and rid is None and waiting and rows[waiting[0]]["arrival_us"] <= now:
                free -= 1
                r = slots[slot] = waiting.popleft()
                rows[r].update(admit_us=now, wait_us=now-rows[r]["arrival_us"], slot=slot, batch="A")
                records["admit"].append((now, r, slot))
        group = [r for r in slots if r is not None]
        if not group:
            break
        for r in group:
            rounds[r] += 1
        roots = {r: rows[r]["output"] for r in group}
        picks, gaps = [], {}
        if not ar:
            works.append((step, "D", now, now+d, group))
            now += d
            pools = {}
            for r in group:
                scores, missing = proposal(specs[r], roots[r])
                records["draft_read"].append((step, now, r, roots[r], scores))
                pools[r] = scores
                if online and len(scores) > specs[r]["capacity"]:
                    raise ValueError(f"step {step} request {r!r} pool capacity")
                if missing is not None:
                    gaps[r] = "draft_uncovered"
                    rows[r]["gap_offset"] = missing
                    records["gap"].append((now, r, gaps[r], roots[r], missing))
            if not gaps:
                # Arrival order governs ties even if a younger member holds slot zero.
                trees = [Tree(r, roots[r], pools[r], s.get("budget", s.get("capacity", 32)+1),
                              s.get("goal", 0), s.get("phase_cap", 0))
                         for r, s in specs.items() if r in pools]
                ordering = policy if prefix_rule is None else "global"
                picks, counts = prefix_decision(trees, budget, ordering)
                search.append(counts)
                # An empty forest has just one solution. Bound all other joint
                # enumerations by 2^10 subsets, including on late rounds.
                if len(trees) <= 10 and 0 < counts["candidates"] <= 10:
                    same(picks, decide(trees, budget, ordering), "small-tree optimum")
                if prefix_rule is not None:
                    limits = {r: specs[r]["limit"] for r in group}
                    picks, evidence = prefix_rule(trees, picks, limits, rate, d+x+y)
                    records["analysis"].append(evidence)
                records["select"].append((step, now, picks, budget-len(group)-len(picks)))
                if x:
                    works.append((step, "X", now, now+x, group))
                    now += x
        if not gaps:
            paths = {r: [p for who, p, _ in picks if who == r] for r in group}
            inputs = [(r, rounds[r], roots[r], paths[r], 1+len(paths[r])) for r in group]
            records["verify"].append((step, inputs))
            execution = cost(rate, [item[-1] for item in inputs])
            shapes.append(dict(step=step, **execution))
            done = now + execution["duration_us"]
            works.append((step, "V", now, done, group))
            now = done if ar else done+y
            if done != now:
                works.append((step, "Y", done, now, group))
            records["sync"].append((step, done, now))
            for r in group:
                row, root = rows[r], roots[r]
                matched, extra, reason = match(specs[r], root, paths[r])
                records["verdict"].append((done, r, root, matched, extra, reason))
                tokens = [p[-1] for p in matched]
                if reason != "accepted":
                    tokens.append(extra)  # Also count the unsuccessful read on exhaustion.
                for index, token in enumerate(tokens, start=len(root)):
                    records["target_read"].append((done, r, index, token))
                for p in matched:
                    records["accept"].append((now, r, p))
                row["accepted"] += len(matched)
                output = (matched[-1] if matched else root) + extra
                if output != root:
                    records["commit"].append((now, r, output, list(output[len(root):])))
                    row.update(output=output, first_commit_us=row["first_commit_us"] or now,
                               last_commit_us=now)
                if reason == "target_uncovered":
                    gaps[r] = reason
                    row["gap_offset"] = len(output)
                    records["gap"].append((done, r, reason, output, len(output)))
                elif output.endswith(EOS) or len(output) == row["limit"]:
                    row.update(stop_us=now, stop_reason="eos" if output.endswith(EOS) else "limit")
                    slots[row["slot"]] = None
        if gaps:
            covered = False
            if online:
                rows = {r:q for r,q in rows.items() if q["arrival_us"] <= now}
            for r, row in rows.items():
                if row["stop_us"] is None:
                    row.update(stop_us=now, stop_reason=gaps.get(r, "scenario_uncovered"))
            break
    if online and covered:
        now = max([now] + [q["arrival_us"] for q in rows.values()])
    if any(row["stop_us"] is None for row in rows.values()):
        raise ValueError("input-only derivation did not terminate")
    mean = sum(row["stop_us"] for row in rows.values()) / len(rows) if rows and covered else None
    return dict(drain_us=now, covered=covered, requests=rows, mean_completion_us=mean,
                works=works, shapes=shapes, records=dict(records), search=search)


def same(actual, expected, what):
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError(f"input reference mismatch: {what}")


def check_stream(case, policy, budget, rate, stream, *, prefix_rule=None, online=False, admission=None):
    """Compare observed history only after computing the entire independent expectation."""
    ref = reference(case, policy, budget, rate, prefix_rule=prefix_rule, online=online, admission=admission)
    # Asynchronous arrival-side events can occur inside a physical interval.
    # The online checker audits these separately against the external plan.
    work_stream = stream
    if online:
        work_stream = [e for e in stream if e["event"] not in ("arrival","enqueue") and
                       not (e["event"]=="stop" and not ref["requests"][e["request_id"]]["limit"])]
    ref["work_ids"] = check_work_ids(work_stream)
    events = defaultdict(list)
    for event in stream:
        events[event["event"]].append(event)
    settings, = events["scenario"]
    same(settings["costs"], dict(D=case.get("d", 2), X=case.get("x", 0), Y=case.get("y", 0),
                                 V=rates(rate)), "tariff")
    order = [e["request_id"] for e in events["arrival"]] if online else settings["order"]
    same((settings["m"], order, settings.get("batch_budget"),
          settings.get("policy", settings["mode"])),
         (case.get("m", 1), list(ref["requests"]), budget, policy), "admission and policy")
    ar = policy == "ar_single"
    same(settings["mode"], "ar_single" if ar else "single", "mode")
    reached = [s for s in case["requests"] if s["id"] in ref["requests"]]
    for spec, arrival in zip(reached, events["arrival"], strict=True):
        capacity = spec.get("capacity", 32)
        expected = dict(request_id=spec["id"], limit=spec["limit"], max_depth=spec.get("depth", 1),
                        capacity=capacity, prompt=spec.get("prompt", ""),
                        budget=spec.get("budget", capacity+1))
        if not ar:
            expected.update(goal=spec.get("goal", 0), phase_cap=spec.get("phase_cap", 0))
        same({k: arrival[k] for k in expected}, expected, "request controls")
    same([e["duration_us"] for e in events["start"]], [b-a for _, _, a, b, _ in ref["works"]],
         "duration")
    for phase in ("start", "release"):
        actual = [(e["step"], e["stage"], e["t_us"], e["members"]) for e in events[phase]]
        expected = [(i, stage, a if phase == "start" else b, group)
                    for i, stage, a, b, group in ref["works"]]
        same(actual, expected, phase)
    starts = [e for e in events["start"] if e["stage"] == "V"]
    same([e["rows"] for e in starts], [s["L"] for s in ref["shapes"]], "logical rows")
    same([dict(step=e["step"], **e["execution"]) for e in starts], ref["shapes"], "shape")
    same([(e["step"], [(i["request_id"], i["round_id"], i["prefix"], i["paths"], i["rows"])
                       for i in e["inputs"]]) for e in starts], ref["records"].get("verify", []), "V inputs")
    projections = {
        "admit": lambda e: (e["t_us"], e["request_id"], e["slot"]),
        "draft_read": lambda e: (e["step"], e["t_us"], e["request_id"], e["snapshot"]["prefix"],
                                 {n["path"]: n["score"] for n in e["nodes"]}),
        "select": lambda e: (e["step"], e["t_us"],
                             [(p["request_id"], p["path"], p["phase"]) for p in e["picks"]], e["idle"]),
        "sync": lambda e: (e["step"], e["v_done_us"], e["t_us"]),
        "target_read": lambda e: (e["t_us"], e["request_id"], e["offset"], e["token"]),
        "verdict": lambda e: (e["t_us"], e["request_id"], e["branch_id"], e["matched"],
                              e["extra"], e["reason"]),
        "accept": lambda e: (e["t_us"], e["request_id"], e["path"]),
        "commit": lambda e: (e["t_us"], e["request_id"], e["prefix"], e["tokens"]),
        "gap": lambda e: (e["t_us"], e["request_id"], e["reason"], e["confirmed"], e["offset"]),
    }
    for kind, project in projections.items():
        wanted = ref["records"].get(kind, [])
        if online and kind not in ("admit", "sync"):
            # Independent members can interleave. Bind every record to the
            # request and compare that request's full sequence, including time.
            # All selections belong to one ordered batch sequence, with no request ID.
            observed, expected = defaultdict(list), defaultdict(list)
            for row in wanted:
                owner = None if kind == "select" else row[2 if kind == "draft_read" else 1]
                expected[owner].append(row)
            for e in events[kind]:
                rid = e["request_id"]
                n = len(observed[rid])
                values = project(e)
                if n >= len(expected[rid]) or json.dumps(values, sort_keys=True) != json.dumps(expected[rid][n], sort_keys=True):
                    raise ValueError(f"seq {e['seq']} step {e['step']} request {rid!r} "
                                     f"work {e['work_id'] or e.get('producer')!r} unexpected {kind} record {n}")
                observed[rid].append(values)
            for rid, records in expected.items():
                if len(records) != len(observed[rid]):
                    raise ValueError(f"request {rid!r} missing {kind} record {len(observed[rid])}")
        else:
            same([project(e) for e in events[kind]], wanted, kind)
    same(sorted((e["request_id"], e["t_us"], e["reason"], e["prefix"]) for e in events["stop"]),
         sorted((rid, r["stop_us"], r["stop_reason"], r["output"])
                for rid, r in ref["requests"].items()), "request completion")
    same([(e["t_us"], e["covered"]) for e in events["end"]],
         [(ref["drain_us"], ref["covered"])], "end")
    return ref
