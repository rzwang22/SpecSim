"""Independent CSV contract for priced single batches. No simulator or projection imports."""
from collections import Counter, defaultdict
import csv
import json

# Freeze the public CSV schema here so a common writer change cannot redefine the oracle.
FEES = "L P H V_base_us V_rows_us V_padding_us V_penalty_us"
SHAPE = FEES + " V_method V_bucket V_fallback n member_rows tariff"
SCHEMA = {
    "works": ("case_id work_id step stage batch_id members resource deps ready_us start_us release_us "
              "duration_us rows inputs " + SHAPE),
    "steps": ("case_id step target draft slots balance waiting prepared fallback start_us producer sent_us "
              "verification rows v_done_us y_done_us d_ready_us sync_us sync_wait_us draft_wait_us increments "
              "policy batch_budget select_us candidates selected score idle accepted bonus correction ar "
              "output_tokens " + SHAPE),
    "requests": ("case_id request_id limit arrival_us admit_us wait_us batch slot first_commit_us "
                 "last_commit_us stop_us stop_reason output accepted gap_offset"),
    "allocations": ("case_id step request_id round_id producer root policy batch_budget cap goal phase_cap "
                    "candidates selected rows score phase_left final_left accepted matched reason extra "
                    "delta verification sync_us"),
    "candidates": ("case_id step request_id round_id producer root node_id path parent_id token score "
                   "selected pick_order phase accepted retirement retired_us"),
    "summary": ("case_id mode covered requests steps drain_us output_tokens tokens_per_s accepted rows "
                "dv_overlap_us dy_overlap_us sync_wait_us draft_wait_us fallbacks sends returns D_calls "
                "D_busy_us V_calls V_busy_us X_calls X_busy_us Y_calls Y_busy_us mean_completion_us policy "
                "batch_budget candidates selected score idle bonus correction ar tariff V_fallbacks " + FEES),
}
KEYS = dict(works="case_id work_id", steps="case_id step", requests="case_id request_id",
            allocations="case_id step request_id",
            candidates="case_id request_id round_id producer node_id", summary="case_id")


def identity(name, row):
    return tuple(row[c] for c in KEYS[name].split())


def read_table(name, path):
    fields = SCHEMA[name].split()
    seen = set()
    with path.open(encoding="utf-8", newline="") as f:
        rows = csv.reader(f, strict=True)
        try:
            if next(rows, None) != fields:
                raise ValueError(f"{name} header must be {fields}")
            for values in rows:
                if len(values) != len(fields):
                    raise ValueError(f"{name} line {rows.line_num} expected {len(fields)} cells")
                row = dict(zip(fields, values, strict=True))
                key = identity(name, row)
                if key in seen or not all(key):
                    raise ValueError(f"{name} invalid or duplicate {KEYS[name]} key={key!r}")
                seen.add(key)
                yield row
        except csv.Error as exc:
            raise ValueError(f"{name} line {rows.line_num} invalid CSV") from exc


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def cell(value):
    if isinstance(value, (dict, list)):
        return encoded(value)
    return "" if value is None else str(value)


def compare(name, expected, actual):
    # Deterministic physical, request, publication and allocation orders are part of the archive.
    for row, found in zip(expected, actual):
        for column in SCHEMA[name].split():
            wanted = cell(row[column])
            if found[column] != wanted:
                raise ValueError(f"{name} key={identity(name, row)!r} column={column} "
                                 f"expected {wanted!r}, got {found[column]!r}")
    if len(actual) != len(expected):
        excess = actual if len(actual) > len(expected) else expected
        key = identity(name, excess[min(len(expected), len(actual))])
        raise ValueError(f"{name} extra or missing key={key!r}")


def expect(event, **fields):
    for k, v in fields.items():
        if k not in event or encoded(event[k]) != encoded(v):
            raise ValueError(f"event {event.get('event')} seq={event.get('seq')} inconsistent {k}")


def details(shape):
    if not shape:
        return dict.fromkeys(SHAPE.split())
    return dict(L=shape["L"], P=shape["P"], H=shape["H"], n=shape["n"],
                member_rows=shape["member_rows"], tariff=shape["tariff"],
                V_method=shape["method"], V_bucket=shape["bucket"], V_fallback=shape["fallback"],
                V_base_us=shape["base_us"], V_rows_us=shape["rows_us"], V_penalty_us=shape["penalty_us"],
                V_padding_us=shape["tariff"].get("b", 0) * (shape["P"] - shape["L"]))


def disposition(path, output):
    if output is None:
        return "request_stopped"
    if output.startswith(path):
        return "resolved"
    return "round_closed" if path.startswith(output) else "prefix_conflict"


def decisions(rows, events, specs, group, round_ids, step, picks, verdicts, now):
    """Rebuild node status from input-checked verdicts, including unselected resolved nodes."""
    draft, = [s for s in events["start"] if s["stage"] == "D"]
    producer = draft["work_id"]
    pools = {}
    sources = {}
    snapshots = []
    for e in events["draft_read"]:
        r = e["request_id"]
        root = e["snapshot"]["prefix"]
        spec = specs[r]
        snapshot = dict(work_id=producer, request_id=r, round_id=round_ids[r],
                        prompt=spec["prompt"], prefix=root, parent=root, nodes=[],
                        depth=min(spec["depth"], spec["limit"] - len(root)))
        expect(e, snapshot=snapshot)
        snapshots.append(snapshot)
        sources[r] = dict(request_id=r, producer=producer, round_id=round_ids[r], root=root)
        pools[r] = {n["path"]: n for n in e["nodes"]}
        if list(pools[r]) != sorted(pools[r]) or len(pools[r]) != len(e["nodes"]):
            raise ValueError("unordered or duplicate published paths")
    if "arrival_us" in specs[group[0]]:
        # Physical inputs stay in slot order even when D callbacks interleave.
        by_request = {s["request_id"]: s for s in snapshots}
        snapshots = [by_request[r] for r in group]
    expect(draft, inputs=snapshots)
    rank = {(r, p): (i, phase) for i, (r, p, phase) in enumerate(picks, 1)}
    retired = {(e["request_id"], e["path"]): e for e in events["retire"]}
    expected_count = sum(len(p) for p in pools.values())
    if len(retired) != expected_count or len(events["retire"]) != expected_count:
        raise ValueError("missing or duplicate retirement")
    selected = defaultdict(list)
    first = Counter()
    for r, p, phase in picks:
        selected[r].append(p)
        if phase == 1:
            first[r] += pools[r][p]["score"]
    step["candidates"] = expected_count
    step["selected"] = len(picks)
    step["score"] = sum(pools[r][p]["score"] for r, p, _ in picks)
    common = dict(case_id=step["case_id"], step=step["step"])
    for r in group:
        pool = pools[r]
        matched = verdicts[r]["matched"] if r in verdicts else []
        output = sources[r]["root"] + step["increments"][r] if r in verdicts else None
        for path, node in pool.items():
            parent = pool[path[:-1]]["node_id"] if path[:-1] in pool else None
            expect(node, parent_id=parent, request_id=r, round_id=round_ids[r],
                   token=path[-1], producer=producer)
            order, phase = rank.get((r, path), (None, None))
            why = disposition(path, output)
            expect(retired.get((r, path), {}), node_id=node["node_id"], t_us=now, reason=why,
                   producer=producer, round_id=round_ids[r])
            rows["candidates"].append(dict(**common, **node, root=sources[r]["root"],
                                           selected=int(order is not None), pick_order=order, phase=phase,
                                           accepted=int(path in matched), retirement=why, retired_us=now))

    if not verdicts:  # D gap, including any other member's published but discarded pool.
        return
    choice, = events["select"]
    allocations = []
    selected_ids = {}
    for r, spec in specs.items():  # FIFO arrival order, even when slot replacements are younger.
        if r not in pools:
            continue
        v, pool, goal = verdicts[r], pools[r], spec["goal"]
        score = sum(pool[p]["score"] for p in selected[r])
        selected_ids[r] = [pool[p]["node_id"] for p in selected[r]]
        allocation = dict(**sources[r], cap=spec["budget"], goal=goal, phase_cap=spec["phase_cap"],
                          candidates=[n["node_id"] for n in pool.values()],
                          selected=selected_ids[r], rows=1+len(selected[r]),
                          score=score, phase_left=max(0, goal-first[r]), final_left=max(0, goal-score))
        allocations.append(allocation)
        rows["allocations"].append(dict(**common, **allocation, policy=step["policy"],
                                        batch_budget=step["batch_budget"], accepted=len(v["matched"]),
                                        matched=v["matched"], reason=v["reason"], extra=v["extra"],
                                        delta=step["increments"][r], verification=step["verification"],
                                        sync_us=now))
    expect(choice, allocations=allocations, score=step["score"], rows=step["rows"],
           idle=step["idle"], batch_budget=step["batch_budget"], policy=step["policy"])
    for pick in choice["picks"]:
        r, path = pick["request_id"], pick["path"]
        node = pools[r][path]
        expect(pick, round_id=round_ids[r], node_id=node["node_id"], score=node["score"])
    payload = [dict(request_id=r, selected=selected_ids[r]) for r in group]
    sent, = events["sent"]
    expect(sent, payload=payload, t_us=step["sent_us"])
    for start in events["start"]:
        if start["stage"] == "X":
            expect(start, payload=payload)
        if start["stage"] == "V":
            for item in start["inputs"]:
                expect(item, selected=selected_ids[item["request_id"]])


def totals(key, ref, rows, policy, budget, rate):
    requests = ref["requests"]
    tokens = sum(len(r["output"]) for r in requests.values())
    drain = ref["drain_us"]
    speed = round(tokens * 1e6 / drain, 6) if drain and ref["covered"] else None
    physical = ref["works"]
    sends = len(ref["records"].get("select", []))
    total = dict(case_id=key, mode="ar_single" if budget is None else "single",
                 covered=ref["covered"], requests=len(requests), steps=len(rows["steps"]),
                 drain_us=drain, output_tokens=tokens, tokens_per_s=speed,
                 accepted=sum(r["accepted"] for r in requests.values()),
                 rows=sum(s["L"] for s in ref["shapes"]), dv_overlap_us=0, dy_overlap_us=0,
                 sync_wait_us=0, draft_wait_us=0, fallbacks=0, sends=sends, returns=sends,
                 mean_completion_us=ref["mean_completion_us"], policy=policy, batch_budget=budget,
                 tariff=rate, V_fallbacks=sum(s["fallback"] for s in ref["shapes"]))
    for stage in "DVXY":
        times = [end-begin for _, kind, begin, end, _ in physical if kind == stage]
        total[stage+"_calls"] = len(times)
        total[stage+"_busy_us"] = sum(times)
    for k in "candidates selected score idle bonus correction ar".split():
        total[k] = sum(s[k] for s in rows["steps"])
    for k in FEES.split():
        total[k] = sum(w[k] for w in rows["works"] if w["stage"] == "V")
    return total


def expected_ledger(key, ref, rate, case, policy, budget, stream):
    """Join input-derived intervals to audited event identities, then check every CSV cell."""
    rows = {name: [] for name in SCHEMA}
    specs = {s["id"]: s for s in case["requests"]}
    rows["requests"] = [dict(case_id=key, **r) for r in ref["requests"].values()]
    shapes = {s["step"]: s for s in ref["shapes"]}
    events = defaultdict(lambda: defaultdict(list))
    for e in stream:
        events[e["step"]][e["event"]].append(e)
    starts = (e for e in stream if e["event"] == "start")
    for job, interval, e in zip(ref["work_ids"], ref["works"], starts, strict=True):
        step, stage, begin, end, group = interval
        expect(e, batch_id="A", resource=stream[0]["resources"][stage])
        verification = shapes[step] if stage == "V" else None
        if verification:
            for item in e["inputs"]:
                spec = specs[item["request_id"]]
                expect(item, remaining=spec["limit"] - len(item["prefix"]), budget=spec["budget"])
                if budget is None:
                    expect(item, selected=[])
        inputs = e["source"] if stage in ("X", "Y") else e["inputs"]
        rows["works"].append(dict(case_id=key, step=step, work_id=job, stage=stage, batch_id="A",
                                  members=group, resource=stream[0]["resources"][stage], deps=e["deps"],
                                  ready_us=begin, start_us=begin, release_us=end, duration_us=end-begin,
                                  rows=verification["L"] if verification else None, inputs=encoded(inputs),
                                  **details(verification)))

    requests = ref["requests"]
    rounds = Counter()
    choices = {i: (t, picks, idle) for i, t, picks, idle in ref["records"].get("select", [])}
    for number, by_kind in events.items():
        if number == 0:
            continue
        begin = by_kind["start"][0]["t_us"]
        group = by_kind["start"][0]["members"]
        rounds.update(group)
        slots = [None] * case["m"]
        for r in group:
            slots[requests[r]["slot"]] = r
        waiting = [r for r, q in requests.items() if q["limit"] and q["arrival_us"] <= begin and
                   (q["admit_us"] is None or q["admit_us"] > begin)]
        shape = shapes.get(number)
        chosen, picks, idle = choices.get(number, (None, [], 0))
        v = next((s for s in by_kind["start"] if s["stage"] == "V"), None)
        sent = v["t_us"] if chosen is not None else None
        done = v["t_us"] + shape["duration_us"] if shape else None
        sync = done + (case["y"] if budget is not None else 0) if shape else None
        verdicts = {e["request_id"]: e for e in by_kind["verdict"]}
        reasons = Counter(e["reason"] for e in verdicts.values())
        deltas = {r: "".join(p[-1] for p in e["matched"]) + e["extra"] for r, e in verdicts.items()}
        step = dict(case_id=key, step=number, target="A", draft=None,
                    slots={"A": slots, "B": [None]*case["m"]}, balance=-len(group), waiting=waiting,
                    prepared=False, fallback=False, start_us=begin, select_us=chosen, sent_us=sent,
                    producer=by_kind["start"][0]["work_id"] if chosen is not None else None,
                    verification=v["work_id"] if v else None, rows=shape["L"] if shape else 0,
                    v_done_us=done, y_done_us=sync if budget is not None else None, d_ready_us=None,
                    sync_us=sync, sync_wait_us=0, draft_wait_us=0, increments=deltas if shape else None,
                    policy=policy, batch_budget=budget, candidates=0, selected=0, score=0, idle=idle,
                    accepted=sum(len(e["matched"]) for e in verdicts.values()),
                    bonus=reasons["bonus"], correction=reasons["correction"], ar=reasons["ar"],
                    output_tokens=sum(map(len, deltas.values())), **details(shape))
        if budget is not None:
            decisions(rows, by_kind, specs, group, rounds, step, picks, verdicts, sync or ref["drain_us"])
        rows["steps"].append(step)
    rows["summary"] = [totals(key, ref, rows, policy, budget, rate)]
    return rows


def check_ledger(key, ref, tables, rate, case, policy, budget, stream):
    rows = expected_ledger(key, ref, rate, case, policy, budget, stream)
    for name, expected in rows.items():
        compare(name, expected, tables[name].get(key, []))
