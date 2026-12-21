"""Audit one multi-request trace. No scheduler, drafter or verifier dependencies."""
from collections import deque
from dataclasses import dataclass
import json

from .batch_schema import check_fields
from .budget_replay import check_scores, known_policy, rebuild_selection
from .shape_replay import rebuild_execution, validate_tariff
from .stats import overlap_us

WORK_FIELDS = ("case_id", "work_id", "step", "stage", "batch_id", "members", "resource", "deps",
               "ready_us", "start_us", "release_us", "duration_us", "rows", "inputs")
REQUEST_FIELDS = ("case_id", "request_id", "limit", "arrival_us", "admit_us", "wait_us", "batch",
                  "slot", "first_commit_us", "last_commit_us", "stop_us", "stop_reason", "output",
                  "accepted", "gap_offset")
STEP_FIELDS = ("case_id", "step", "target", "draft", "slots", "balance", "waiting", "prepared",
               "fallback", "start_us", "producer", "sent_us", "verification", "rows", "v_done_us",
               "y_done_us", "d_ready_us", "sync_us", "sync_wait_us", "draft_wait_us", "increments")
PHASES = ("create", "ready", "start", "complete", "release")
START_FIELDS = {"D": {"inputs"}, "V": {"inputs", "rows"}, "X": {"source"}, "Y": {"source"}}
START_FIELDS["W"] = {"destination"}
RESERVED = set().union(*START_FIELDS.values())


def check(ok, message):
    if not ok:
        raise ValueError(f"invalid batch trace: {message}")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def work_id(value):
    return type(value) is str and bool(value.strip())


def expect(record, **fields):
    for k, v in fields.items():
        # Strictly distinguish JSON integers, booleans and floats, even inside snapshots.
        check(encode(record[k]) == encode(v), f"seq {record['seq']} unexpected {k}")


@dataclass
class Call:
    create: dict
    ready: dict
    start: dict
    complete: dict
    release: dict

    @property
    def key(self):
        return self.start["work_id"]

    @property
    def end(self):
        return self.release["t_us"]

    def row(self):
        row = {k: self.start[k] for k in ("case_id", "work_id", "step", "stage", "batch_id",
                                          "resource", "duration_us")}
        fields = START_FIELDS[row["stage"]]
        payload = self.start["destination" if "destination" in fields else "source" if "source" in fields else "inputs"]
        return dict(**row, members=encode(self.start["members"]), deps=encode(self.start["deps"]),
                    ready_us=self.ready["t_us"], start_us=self.start["t_us"], release_us=self.end,
                    rows=self.start["rows"] if "rows" in fields else None, inputs=encode(payload))


def physical(events, settings, online=False, *, invoice=None, routed=False):
    """Match unique work intervals first. Only then interpret member events."""
    stages = set("DVXYW" if routed else "DVXY")
    resources = settings["resources"]
    check(isinstance(resources, dict) and set(resources) == stages
          and all(isinstance(v, str) and v.strip() for v in resources.values()), "device map")
    costs = settings["costs"]
    check(set(costs) == stages and all(type(costs[k]) is int and costs[k] >= 0
          for k in "DXY") and costs["D"] > 0, "cost model")
    shaped = isinstance(costs["V"], dict)
    if shaped:
        check(settings["mode"] in ("single", "ar_single"), "shape model requires a single batch")
        validate_tariff(costs["V"])
    else:
        check(type(costs["V"]) is int and costs["V"] > 0, "verification cost")
    timeline, jobs, devices, released = deque(), {}, {}, set()
    now = 0
    for seq, e in enumerate(events, 1):
        expect(e, seq=seq, case_id=settings["case_id"])
        if "batch_budget" in settings or settings["mode"] == "ar_single":
            if routed and (e["event"] in ("route", "receipt") or e["stage"] == "W"):
                from .route_replay import fields
                fields(e)
            else:
                check_fields(e, "batch_budget" in settings, online, online and settings.get("protocol") == "online-2")
        check(type(e["t_us"]) is int and e["t_us"] >= now, "clock")
        now = e["t_us"]
        key, stage, event = e["work_id"], e["stage"], e["event"]
        # Check before hashing. 1 == True == 1.0 in a dict, and 1 and "1"
        # become indistinguishable CSV keys. Never stringify or trim IDs.
        if key is not None or event in PHASES or stage is not None:
            check(work_id(key), f"seq {seq} invalid work_id")
        check(isinstance(e["deps"], list) and all(map(work_id, e["deps"])),
              f"seq {seq} invalid dependency")
        check(("execution" in e) == (shaped and stage == "V" and event == "start"),
              "unexpected or missing execution shape")
        check(("duration_us" in e) == (event == "start"), "unexpected or missing duration")
        sends = event == "sent" or (stage == "X" and event == "start")
        check(("payload" in e) == (sends and "batch_budget" in settings),
              "unexpected or missing send payload")
        if key is None:
            if event in ("scenario", "step", "select", "sent", "returned", "sync", "swap", "end"):
                expect(e, request_id=None, members=[])
            expect(e, stage=None, resource=None, deps=[], batch_id=None,
                   members=[] if e["request_id"] is None else [e["request_id"]])
        else:
            check(type(e["step"]) is int and e["step"] > 0, "invalid work step")
            if event == "create":
                check(key not in jobs and stage in settings["costs"] and e["members"]
                      and set(e["deps"]) <= released, "duplicate, empty or premature work")
                jobs[key] = []
            else:
                check(key in jobs, f"seq {seq} unknown work_id")
                first = jobs[key][0]
                expect(e, **{k: first[k] for k in ("members", "step", "batch_id", "stage", "deps")})
            expect(e, resource=settings["resources"][stage])
            if event in PHASES or event == "prepared":
                expect(e, request_id=e["members"][0] if len(e["members"]) == 1 else None)
            if event in PHASES:
                expect(e, branch_id=None)
                group = jobs[key]
                check(event == PHASES[len(group)], "work lifecycle")
                group.append(e)
                resource = e["resource"]
                if event == "start":
                    check(RESERVED.intersection(e) == START_FIELDS[stage],
                          f"{key} incompatible or missing start fields")
                    check(resource not in devices, "double booking")
                    devices[resource] = key
                    if shaped and stage == "V":
                        if invoice is not None:
                            invoice(e)
                        else:
                            execution = rebuild_execution(costs["V"], e["inputs"])
                            expect(e, execution=execution, rows=execution["L"],
                                   duration_us=execution["duration_us"])
                    else:
                        expect(e, duration_us=costs[stage])
                if event == "release":
                    check(devices.pop(resource) == key, "wrong device owner")
                    released.add(key)
                    check(group[3]["t_us"] == now and now > group[2]["t_us"]
                          and now - group[2]["t_us"] == group[2]["duration_us"], "duration")
                continue
            check(key in released, "premature read or settlement")
        timeline.append(e)
    check(not devices and released == jobs.keys(), "unreleased or missing work")
    calls = [Call(*group) for group in jobs.values()]
    return timeline, sorted(calls, key=lambda c: c.start["seq"])


class Audit:
    online = False
    invoice = None
    routed = False
    supports_policy = staticmethod(known_policy)

    def __init__(self, events):
        settings = events[0]
        timeline, self.calls = physical(events, settings, self.online, invoice=self.invoice, routed=self.routed)
        # D callbacks can interleave with V reads and Y returns on other devices.
        # Join their stream at the required send (or abort) and sync boundaries.
        self.drafts = deque(e for e in timeline if e["stage"] == "D")
        self.events = deque(e for e in timeline if e["stage"] != "D")
        self.case = settings["case_id"]
        self.mode = settings["mode"]
        self.dynamic = "batch_budget" in settings
        check(self.dynamic == ("policy" in settings), "partial selection settings")
        if self.dynamic:
            self.budget = settings["batch_budget"]
            self.policy = settings["policy"]
            check(self.mode == "single" and type(self.budget) is int and self.budget >= 0
                  and isinstance(self.policy, str) and self.supports_policy(self.policy),
                  "invalid selection settings")
            self.nodes = {}
        self.costs = settings["costs"]
        self.shared = settings["resources"]["D"] == settings["resources"]["V"]
        self.number = 0
        self.take("scenario", 0)
        m = settings["m"]
        check(self.mode in ("single", "dual", "ar", "serial", "ar_single") and type(m) is int and m > 0,
              "mode or capacity")
        self.jobs = {}
        for c in self.calls:
            index = tuple(c.start[k] for k in ("step", "batch_id", "stage"))
            check(index not in self.jobs, "duplicate stage in batch step")
            self.jobs[index] = c
        self.slots = {b: [None] * m for b in "AB"}
        self.waiting = deque()
        self.requests, self.params, self.prepared, self.gaps = {}, {}, {}, {}
        self.seen, self.steps = set(), []
        self.ordinal = {}
        self.target = "A"
        self.barrier = []
        if self.online:
            return  # the online variant consumes arrival records at their event times
        check(isinstance(settings["order"], list), "request order")
        for rid in settings["order"]:
            check(isinstance(rid, str) and rid and rid not in self.requests, "request identity")
            arrival = self.take("arrival", 0, request_id=rid)
            self.params[rid] = arrival
            limit = arrival["limit"]
            check(type(limit) is int and limit >= 0 and all(type(arrival[k]) is int
                  and arrival[k] > 0 for k in ("max_depth", "capacity", "budget")), "limits")
            if self.dynamic:
                check(all(type(arrival[k]) is int and arrival[k] >= 0
                          for k in ("goal", "phase_cap")), "invalid progress limits")
            self.ordinal[rid] = 1
            row = self.requests[rid] = dict.fromkeys(REQUEST_FIELDS)
            row.update(case_id=self.case, request_id=rid, limit=limit, arrival_us=0,
                       output="", accepted=0)
            if limit:
                self.take("enqueue", 0, request_id=rid)
                self.waiting.append(rid)
            else:
                self.stop(rid, "limit", 0)
        if self.dynamic:
            check(self.budget >= min(m, len(self.waiting)), "insufficient root rows")
        while self.waiting:
            side = "A" if self.mode in ("single", "ar_single") or self.balance() >= 0 else "B"
            if None not in self.slots[side]:
                break
            self.admit(side, 0)

    def take(self, kind, time, call=None, **fields):
        if call and call.start["stage"] == "D":
            e = self.drafts.popleft()
            check(e["seq"] < self.events[0]["seq"], "draft settled after its consumer")
        else:
            e = self.events.popleft()
        fields.setdefault("branch_id", None)  # Only explicitly rooted callbacks have a branch.
        expect(e, event=kind, t_us=time, step=self.number, work_id=call.key if call else None, **fields)
        return e

    def group(self, side):
        return [r for r in self.slots[side] if r is not None]

    def balance(self):
        return len(self.group("B")) - len(self.group("A"))

    def admit(self, side, t):
        slot = self.slots[side].index(None)
        rid = self.waiting.popleft()
        self.slots[side][slot] = rid
        self.take("admit", t, request_id=rid, batch=side, slot=slot, balance=self.balance())
        self.requests[rid].update(admit_us=t, wait_us=t-self.requests[rid]["arrival_us"], batch=side, slot=slot)

    def stop(self, rid, reason, t):
        row = self.requests[rid]
        check(row["stop_us"] is None, "double stop")
        self.take("stop", t, request_id=rid, prefix=row["output"], reason=reason)
        row.update(stop_us=t, stop_reason=reason)
        if row["batch"]:
            side, slot = row["batch"], row["slot"]
            self.slots[side][slot] = None
            self.take("recycle", t, request_id=rid, batch=side, slot=slot, balance=self.balance())

    def call(self, side, stage, ready, deps, *, after, start=None):
        c = self.jobs.pop((self.number, side, stage))
        # physical() already proves create < ready < start and checks releases.
        check(after["seq"] < c.create["seq"], f"{c.key} created before {after['event']}")
        expect(c.create, members=self.group(side), t_us=ready, deps=list(dict.fromkeys(deps)))
        expect(c.ready, t_us=ready)
        expect(c.start, t_us=ready if start is None else start)
        return c

    def gap(self, c, rid, reason, prefix, provided=0):
        offset = len(prefix) + provided
        event = self.take("gap", c.end, c, request_id=rid, offset=offset,
                          confirmed=prefix, reason=reason)
        self.gaps[rid] = reason
        self.requests[rid]["gap_offset"] = offset
        return event

    def node_paths(self, kind, rid, pool, *, discard=False):
        """Consume callbacks by path, leaving the canonical pool in declaration order."""
        pending = kind == "pending"
        if not self.online and (pending or discard):
            yield from pool  # Preserve the older protocols' ordered callbacks.
            return
        queue = self.drafts if pending else self.events
        remaining = set(pool)
        while remaining:
            check(queue, f"missing {kind} for {rid!r}")
            event = queue[0]
            where = f"seq {event['seq']} {kind} request {rid!r}"
            check(event["event"] == kind and event["request_id"] == rid, f"{where} missing callback")
            path = event["path"]
            check(path in remaining, f"{where} duplicate or unknown path {path!r}")
            if pending:
                check(path[:-1] not in remaining, f"{where} child {path!r} before parent")
            remaining.remove(path)
            yield path

    def draft(self, c):
        missing = False
        snapshots = []
        for rid in c.start["members"]:
            params, row = self.params[rid], self.requests[rid]
            root = row["output"]
            depth = min(row["limit"] - len(root), params["max_depth"])
            snapshot = dict(work_id=c.key, request_id=rid, round_id=self.ordinal[rid],
                            prompt=params["prompt"], prefix=root, parent=root, depth=depth, nodes=[])
            snapshots.append(snapshot)
            check(rid not in self.prepared, "overwriting prepared draft")
            e = self.take("draft_read", c.end, c, request_id=rid, branch_id=root,
                          snapshot=snapshot, more=False)
            nodes, status = e["nodes"], e["status"]
            check(status in ("hit", "miss", "draft_uncovered") and isinstance(nodes, list)
                  and len(nodes) <= params["capacity"] and bool(nodes) == (status == "hit"),
                  "draft result")
            if "provided" in e:
                check(status == "draft_uncovered" and type(e["provided"]) is int
                      and 0 < e["provided"] < depth, "invalid partial draft length")
            if status == "draft_uncovered":
                missing = True
                self.gap(c, rid, status, root, e.get("provided", 0))
                continue
            if self.dynamic:
                check_scores(root, nodes)
                self.nodes[rid] = nodes
            pool, scores = {}, {}
            for node in nodes:
                path, key = node["path"], node["node_id"]
                check(isinstance(key, str) and key and (rid, key) not in self.seen
                      and path.startswith(root) and path not in pool and "␃" not in path[:-1]
                      and len(root) < len(path) <= len(root) + depth, "illegal node")
                parent = None if path[:-1] == root else pool[path[:-1]]
                expected = dict(request_id=rid, path=path, node_id=key, parent_id=parent,
                                producer=c.key, round_id=self.ordinal[rid], token=path[-1])
                score = {"score": node["score"]} if self.dynamic else {}
                check(encode(node) == encode(expected | score), "foreign or malformed node")
                pool[path] = key
                scores[path] = score
                self.seen.add((rid, key))
            for path in self.node_paths("pending", rid, pool):
                self.take("pending", c.end, c, branch_id=root, request_id=rid, path=path,
                          producer=c.key, parent_id=pool.get(path[:-1]), node_id=pool[path],
                          reason="draft_complete", **scores[path])
            self.prepared[rid] = (c.key, pool)
        expect(c.start, inputs=snapshots)
        if not missing:
            return self.take("prepared", c.end, c)

    def select(self, now, source, group):
        event = self.take("select", now, producer=source, policy=self.policy,
                          batch_budget=self.budget)
        check(self.nodes.keys() == set(group), "incomplete or stale candidate publication")
        fields, selected = rebuild_selection(event["picks"], source, self.policy, self.budget,
                                             self.nodes, self.params, self.requests, self.ordinal,
                                             self.costs)
        expect(event, **fields)
        check(("analysis" in event) == ("analysis" in fields), "unexpected policy evidence")
        self.nodes.clear()
        return event, selected

    def validate_inputs(self, c, producer, selected):
        inputs = []
        for rid in c.start["members"]:
            actual, pool = self.prepared[rid] if producer else (None, {})
            check(actual == producer, "prepared source")
            if selected is not None:
                pool = selected[rid]
            row = self.requests[rid]
            budget = self.params[rid]["budget"]
            check(1 + len(pool) <= budget, "row budget")
            inputs.append(dict(request_id=rid, prefix=row["output"], producer=producer,
                               remaining=row["limit"] - len(row["output"]), budget=budget,
                               round_id=self.ordinal[rid], paths=list(pool), selected=list(pool.values()),
                               rows=1 + len(pool)))
        expect(c.start, inputs=inputs, rows=sum(i["rows"] for i in inputs))

    def verify(self, c, selected):
        results = {}
        for rid in c.start["members"]:
            source, published = self.prepared.pop(rid) if self.mode not in ("ar", "ar_single") else (None, {})
            pool = published if selected is None else selected[rid]
            row = self.requests[rid]
            root = cursor = row["output"]
            matched, extra = [], ""
            while True:
                read = self.take("target_read", c.end, c, request_id=rid, branch_id=root,
                                 offset=len(cursor))
                token = read["token"]
                check(isinstance(token, str) and len(token) <= 1, "target token")
                if not token:
                    reason = "target_uncovered"
                    break
                if cursor + token not in pool:
                    extra = token
                    reason = ("correction" if any(p[:-1] == cursor for p in pool)
                              else "bonus" if matched else "ar")
                    cursor += token
                    break
                cursor += token
                matched.append(cursor)
                if cursor.endswith("␃") or len(cursor) == row["limit"]:
                    reason = "accepted"
                    break
            settled = self.take("verdict", c.end, c, request_id=rid, branch_id=root,
                                matched=matched, extra=extra, reason=reason)
            if reason == "target_uncovered":
                settled = self.gap(c, rid, reason, cursor)
            results[rid] = (cursor, matched, reason, published, source)
        return results, settled  # Last member of the nonempty, frozen batch.

    def commit(self, c, t, rid, cursor, matched, reason, pool, source):
        row = self.requests[rid]
        root = row["output"]
        delta = cursor[len(root):]
        identity = {"round_id": self.ordinal[rid]} if self.dynamic else {}
        for path in matched:
            self.take("accept", t, c, request_id=rid, branch_id=root, path=path,
                      producer=source, node_id=pool[path], token=path[-1], **identity)
        if delta:
            self.take("commit", t, c, request_id=rid, branch_id=root, prefix=cursor,
                      tokens=list(delta), reason=reason)
            row.update(output=cursor, last_commit_us=t, first_commit_us=row["first_commit_us"] or t)
        row["accepted"] += len(matched)
        self.ordinal[rid] += 1
        for path in self.node_paths("retire", rid, pool):
            why = ("resolved" if cursor.startswith(path) else
                   "round_closed" if path.startswith(cursor) else "prefix_conflict")
            self.take("retire", t, c, request_id=rid, branch_id=root, path=path,
                      node_id=pool[path], producer=source, reason=why, **identity)
        if rid in self.gaps:
            self.stop(rid, self.gaps[rid], t)
        elif cursor.endswith("␃") or len(cursor) == row["limit"]:
            self.stop(rid, "eos" if cursor.endswith("␃") else "limit", t)
        return delta

    def step(self, now):
        self.number += 1
        side = self.target
        other = "B" if side == "A" else "A"
        group = self.group(side)
        parallel = self.mode == "dual" and bool(self.group(other))
        prepared = group[0] in self.prepared
        source = self.prepared[group[0]][0] if prepared else None
        fallback = self.mode == "dual" and not parallel and not prepared
        decision = self.take("step", now, target=side, draft=other if parallel else None,
                             slots=self.slots, waiting=list(self.waiting), balance=self.balance(),
                             prepared=prepared, producer=source, fallback=fallback)
        if self.routed:
            now, decision = self.route(now, decision, group)
        ar = self.mode in ("ar", "ar_single")
        row = dict.fromkeys(STEP_FIELDS)
        row.update(case_id=self.case, step=self.number, target=side, draft=other if parallel else None,
                   slots=encode(self.slots), balance=self.balance(), waiting=encode(list(self.waiting)),
                   prepared=prepared, fallback=fallback, start_us=now, rows=0,
                   sync_wait_us=0, draft_wait_us=0)
        self.steps.append(row)
        trigger = self.barrier
        launch = decision
        selected = None
        if not ar:
            available = decision  # A reused draft was settled before the preceding sync.
            if not prepared:
                d = self.call(side, "D", now, trigger, after=decision)
                available = self.draft(d)
                if not available:
                    return d.end
                source, now = d.key, d.end
            transfer = {}
            if self.dynamic:
                available, selected = self.select(now, source, group)
                transfer["payload"] = [dict(request_id=r, selected=list(selected[r].values()))
                                       for r in group]
            trigger = [*trigger, source]
            if self.costs["X"]:
                x = self.call(side, "X", now, trigger, after=available)
                trigger = [x.key]
                expect(x.start, source=source, **transfer)
                now = x.end
            sent = self.take("sent", now, batch=side, producer=source, recipients=group, **transfer)
            if self.costs["X"]:
                check(x.release["seq"] < sent["seq"], "send before release")
            launch = sent
            row.update(sent_us=now, producer=source)
        v = self.call(side, "V", now, trigger if ar else [*trigger, source], after=launch)
        self.validate_inputs(v, source, selected)
        d_end = None
        if parallel:
            d = self.call(other, "D", now, trigger, after=launch, start=v.end if self.shared else now)
            d_end = d.end
        results, settled = self.verify(v, selected)
        receipt = v
        if not ar and self.costs["Y"]:
            receipt = self.call(side, "Y", v.end, [v.key], after=settled)
            expect(receipt.start, source=v.key)
        returned = receipt.end
        if not ar:
            ack = self.take("returned", returned, batch=side, source=v.key, recipients=group)
            check(receipt.release["seq"] < ack["seq"], "return before release")
        if parallel:
            self.draft(d)  # Independent of the return, but must precede sync.
        self.barrier = [receipt.key] + ([d.key] if parallel else [])
        sync = max(returned, d_end or 0)
        clocks = dict(verification=v.key, v_done_us=v.end, y_done_us=None if ar else returned,
                      d_ready_us=d_end)
        self.take("sync", sync, target=side, **clocks)
        deltas = {rid: self.commit(v, sync, rid, *result) for rid, result in results.items()}
        row.update(**clocks, sync_us=sync, rows=v.start["rows"], increments=encode(deltas),
                   sync_wait_us=sync-returned, draft_wait_us=sync-d_end if parallel else 0)
        if not self.gaps and not self.online:
            if self.group(other):
                self.take("swap", sync, previous=side, target=other, balance=self.balance())
                self.target = other
            while self.waiting and None in self.slots[side]:
                self.admit(side, sync)
        return sync

    def boundary(self, now):
        return now

    def run(self):
        now = self.boundary(0)
        while not self.gaps and self.group(self.target):
            now = self.boundary(self.step(now))
        if self.gaps:
            for rid, row in self.requests.items():
                if row["stop_us"] is not None:
                    continue
                if rid in self.prepared:
                    producer, pool = self.prepared.pop(rid)
                    self.take("discard", now, request_id=rid, reason="scenario_uncovered",
                              producer=producer, selected=list(pool.values()))
                    if self.dynamic:
                        self.nodes.pop(rid)
                        for path in self.node_paths("retire", rid, pool, discard=True):
                            self.take("retire", now, request_id=rid, branch_id=row["output"],
                                      path=path, node_id=pool[path], producer=producer,
                                      round_id=self.ordinal[rid], reason="request_stopped")
                self.stop(rid, self.gaps.get(rid, "scenario_uncovered"), now)
        self.take("end", now, covered=not self.gaps)
        check(not self.jobs and not self.events and not self.drafts and not self.prepared and
              (not self.dynamic or not self.nodes) and
              all(r["stop_us"] is not None for r in self.requests.values()), "residual work")
        works = [c.row() for c in self.calls]
        total = self.summary(now)
        check(sum(w["rows"] for w in works if w["stage"] == "V") == total["rows"],
              "physical and per-step verification rows disagree")
        return works, self.steps, list(self.requests.values()), total

    def summary(self, now):
        requests, steps = list(self.requests.values()), self.steps
        tokens = sum(len(r["output"]) for r in requests)
        spans = {s: [(c.start["t_us"], c.end) for c in self.calls if c.start["stage"] == s]
                 for s in "DVXY"}
        out = dict(case_id=self.case, mode=self.mode, covered=not self.gaps, requests=len(requests),
                   steps=len(steps), drain_us=now, output_tokens=tokens,
                   tokens_per_s=round(tokens * 1e6 / now, 6) if now and not self.gaps else None,
                   accepted=sum(r["accepted"] for r in requests),
                   rows=sum(s["rows"] for s in steps),
                   dv_overlap_us=overlap_us(spans["D"], spans["V"]),
                   dy_overlap_us=overlap_us(spans["D"], spans["Y"]),
                   sync_wait_us=sum(s["sync_wait_us"] for s in steps),
                   draft_wait_us=sum(s["draft_wait_us"] for s in steps),
                   fallbacks=sum(s["fallback"] for s in steps),
                   sends=sum(s["sent_us"] is not None for s in steps),
                   returns=sum(s["y_done_us"] is not None for s in steps))
        for stage, intervals in spans.items():
            out[stage + "_calls"] = len(intervals)
            out[stage + "_busy_us"] = sum(end - start for start, end in intervals)
        if self.mode == "ar_single":
            out["mean_completion_us"] = mean_completion(requests, not self.gaps)
        return out


def mean_completion(requests, covered):
    if covered and requests:
        return sum(r["stop_us"] - r["arrival_us"] for r in requests) / len(requests)


def replay(events):
    """Reconstruct work, step, request and global ledgers without private tapes."""
    try:
        return Audit(list(events)).run()
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"malformed or missing batch event: {exc}") from exc
