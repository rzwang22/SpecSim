"""Online protocol audit, using only event records, not schedules or simulator state."""

from collections import deque
from itertools import groupby
import re

from .batch_stats import Audit, check, expect, REQUEST_FIELDS
from .flow_metrics import INTERVAL, LATENCIES, REQUEST_EXTRA, TOKEN, measure
from .shape_tables import COLUMNS, trial

QUOTES = (
    "case_id step select_us n B clipped k L P H idle numerator V_us fallback penalty_us "
    "step_us chosen work_id"
).split()
SUMMARY = (
    "case_id mode covered requests steps drain_us output_tokens tokens_per_s accepted rows "
    "dv_overlap_us dy_overlap_us sync_wait_us draft_wait_us fallbacks sends returns D_calls "
    "D_busy_us V_calls V_busy_us X_calls X_busy_us Y_calls Y_busy_us mean_completion_us policy "
    "batch_budget candidates selected score idle bonus correction ar tariff V_fallbacks L P H "
    "V_base_us V_rows_us V_padding_us V_penalty_us status active_span_us idle_us peak_queue "
    "queue_area_us system_area_us window_tokens_per_s"
).split() + [
    metric + "_" + stat
    for metric in (*LATENCIES, "gap_us", "commit_gap_us")
    for stat in ("n", "mean", "p50", "p95")
]
TABLES = dict(
    COLUMNS,
    summary=SUMMARY,
    requests=(*REQUEST_FIELDS, *REQUEST_EXTRA),
    quotes=QUOTES,
    tokens=TOKEN,
    intervals=INTERVAL,
)


def independent_runs(records, members, zero, deferred):
    """Read one uninterrupted block at a time, never crossing a barrier.

    The shared batch audit expects slot order. Preserve every per-request
    subsequence and original seq. Admit, dispatch, sync and end stay in place.
    """

    # The final sweep consumes all remaining requests in admission-source
    # order, including those that never obtained a slot.
    arrivals_seen = []

    def block(e):
        kind = e["event"]
        rid = e["request_id"]
        if kind in ("arrival", "enqueue") or kind == "stop" and rid in zero:
            category = "notifications"
        elif kind in ("draft_read", "pending") or kind == "gap" and e["stage"] == "D":
            category = "draft"
        elif kind in ("target_read", "verdict", "gap"):
            category = "read"
        elif kind in ("accept", "commit", "retire") and e["work_id"] is not None:
            # A survivor still settles its V result before gap cleanup.
            category = "settle"
        elif kind in ("discard", "retire", "stop", "recycle") and (e["step"], rid) in deferred:
            category = "cleanup"
        elif kind in ("stop", "recycle"):
            category = "settle"
        else:
            category = None
        return e["t_us"], e["step"], category

    for (_, step, category), batch in groupby(records, key=block):
        if category is None:
            yield from batch
            continue
        parts = {}
        arrivals, queued = [], []
        for e in batch:
            rid = e["request_id"]
            parts.setdefault(rid, []).append(e)
            if category == "notifications":
                if e["event"] == "arrival":
                    arrivals.append(rid)
                else:
                    check(rid in arrivals, f"seq {e['seq']} notice before arrival")
                    if e["event"] == "enqueue":
                        queued.append(rid)
        if category == "notifications":
            check(queued == [r for r in arrivals if r not in zero], f"seq {e['seq']} FIFO enqueue")
            check(len(set(arrivals)) == len(arrivals), f"seq {e['seq']} duplicate arrival")
            arrivals_seen.extend(arrivals)
            order = arrivals
        elif category == "cleanup":
            order = arrivals_seen
        else:
            order = members[step]
        for rid in order:
            yield from parts.pop(rid, [])
        check(not parts, f"seq {e['seq']} event outside active batch")


class OnlineAudit(Audit):
    online = True
    protocol = "online-1"

    def __init__(self, events):
        self.at = events[0]
        for e in events:
            self.at = e
            if e["event"] in {"arrival", "enqueue", "stop", "recycle", "admit"}:
                expect(e, work_id=None, stage=None, resource=None, batch_id=None, deps=[])
        super().__init__(events)
        header = events[0]
        devices = dict(D="draft", V="verify", X="link", Y="link")
        if self.routed:
            devices["W"] = "switch"
        expect(header, protocol=self.protocol, resources=devices)
        check(
            isinstance(self.costs["V"], dict) and self.mode == ("single" if self.dynamic else "ar_single"),
            "online mode",
        )
        if self.dynamic:
            check(self.budget >= header["m"] and self.policy != "custom", "online budget or policy")
        # The order of physical counter updates is observable, independently
        # of the slot-order traversal used below for the logical evidence.
        balance = 0
        self.recycled, self.settled = {}, {}
        members, zero, deferred = {}, set(), set()
        for e in events:
            kind, rid = e["event"], e["request_id"]
            if kind == "start":
                members[e["step"]] = e["members"]
            elif kind == "arrival" and not e["limit"]:
                zero.add(rid)
            elif kind == "stop" and e["reason"] in ("draft_uncovered", "scenario_uncovered"):
                deferred.add((e["step"], rid))
            elif kind in ("admit", "recycle"):
                balance += 1 if kind == "recycle" else -1
                expect(e, balance=balance)
                if kind == "recycle":
                    self.recycled[e["seq"]] = balance
            elif kind == "verdict" or kind == "gap" and e["stage"] == "V":
                self.settled[e["step"]] = e
        self.events = deque(independent_runs(self.events, members, zero, deferred))
        self.drafts = deque(independent_runs(self.drafts, members, zero, deferred))
        self.release = {c.end: c.release["seq"] for c in self.calls}
        for e in events:
            if e["event"] == "arrival":
                check(e["seq"] > self.release.get(e["t_us"], 0), "arrival before same-tick release")

    def receive(self):
        event = self.at = self.events[0]
        rid, t = event["request_id"], event["t_us"]
        check(isinstance(rid, str) and rid.strip() and rid not in self.params, "duplicate or invalid arrival")
        a = super().take("arrival", t, request_id=rid, rank=len(self.params))
        limit = a["limit"]
        check(
            isinstance(a["prompt"], str)
            and type(limit) is int
            and limit >= 0
            and all(type(a[k]) is int and a[k] > 0 for k in ("max_depth", "capacity", "budget")),
            "arrival fields",
        )
        if self.dynamic:
            check(all(type(a[k]) is int and a[k] >= 0 for k in ("goal", "phase_cap")), "progress settings")
        self.params[rid], self.ordinal[rid] = a, 1
        self.requests[rid] = dict.fromkeys(REQUEST_FIELDS) | dict(
            case_id=self.case, request_id=rid, limit=limit, arrival_us=t, output="", accepted=0
        )
        if limit:
            super().take("enqueue", t, request_id=rid)
            self.waiting.append(rid)
        else:
            self.stop(rid, "limit", t)

    def take(self, kind, time, call=None, **fields):
        # The base audit consumes D callbacks separately. Intermediate arrivals
        # never change the frozen group, the service clocks or the step number.
        while (
            self.events
            and self.events[0]["event"] == "arrival"
            and (
                self.events[0]["t_us"] < time
                or (self.events[0]["t_us"] == time and kind in ("sent", "select"))
            )
        ):
            self.receive()
        draft = call and call.start["stage"] == "D"
        queue = self.drafts if draft else self.events
        if not queue or (draft and queue[0]["work_id"] != call.key):
            raise ValueError(f"missing {kind} for {call.key if call else 'logical event'}")
        self.at = queue[0]
        if kind == "recycle" and self.at["event"] == kind:
            fields["balance"] = self.recycled[self.at["seq"]]
        return super().take(kind, time, call, **fields)

    def call(self, side, stage, ready, deps, *, after, start=None):
        if stage == "Y":
            # Last in real sequence, which may not be the final physical slot.
            after = self.settled[self.number]
        self.at = after
        return super().call(side, stage, ready, deps, after=after, start=start)

    def admission_count(self, now):
        return min(len(self.waiting), self.slots["A"].count(None))

    def boundary(self, now):
        while True:
            while self.events and self.events[0]["event"] == "arrival" and self.events[0]["t_us"] <= now:
                self.receive()
            if self.gaps:
                return now
            if self.waiting or self.group("A"):
                for _ in range(self.admission_count(now)):
                    self.admit("A", now)
            if self.group("A") or self.events[0]["event"] != "arrival":
                return now
            now = self.events[0]["t_us"]


def audit(stream, observed, auditor=OnlineAudit):
    # The shared audit reports seq on field errors. Preserve its diagnostic
    # and add the current callback for missing records or a broken identity.
    cursor = None
    try:
        cursor = auditor(stream)
        works, steps, requests, total = cursor.run()
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        match = re.search(r"seq (\d+)", str(exc))
        row = cursor.at if cursor else stream[0]
        if match and 1 <= int(match[1]) <= len(stream):
            row = stream[int(match[1]) - 1]
        elif cursor and cursor.drafts and str(exc).endswith("residual work"):
            row = cursor.drafts[0]
        if isinstance(exc, KeyError) and cursor and cursor.events:
            row = cursor.events[0]
        owner = row.get("work_id") or row.get("producer") or row.get("source") or row.get("verification")
        detail = f"missing field or identity {exc}" if isinstance(exc, KeyError) else str(exc)
        raise ValueError(
            f"seq {row.get('seq')} step {row.get('step')} request {row.get('request_id')!r} "
            f"work {owner!r} {row.get('event')} {detail}"
        ) from exc
    measured = measure(stream)
    observed.update(measured)
    for row in requests:
        r = measured["requests"][row["request_id"]]
        for k in ("arrival_us", "admit_us", "stop_us", "wait_us", "first_commit_us", "last_commit_us"):
            check(row[k] == r[k], f"request {row['request_id']} {k}")
        row.update({k: r[k] for k in REQUEST_EXTRA})
    total.update(measured["summary"])
    return works, steps, requests, total


def prices(stream):
    starts = {e["step"]: e for e in stream if e["event"] == "start" and e["stage"] == "V"}
    for e in stream:
        if e["event"] != "select" or "analysis" not in e:
            continue
        decision = e["analysis"]
        if "choices" in decision:  # Joint subtrees have their own ledger.
            continue
        v = starts[e["step"]]
        for q in decision["quotes"]:
            chosen = decision["chosen"] == q["k"]
            if chosen:
                expect(
                    dict(v["execution"], seq=v["seq"]),
                    duration_us=q["V_us"],
                    **{k: q[k] for k in ("L", "P", "H", "fallback", "penalty_us")},
                )
            yield dict(
                case_id=e["case_id"],
                step=e["step"],
                select_us=e["t_us"],
                n=len(e["allocations"]),
                B=e["batch_budget"],
                clipped=len(decision["clipped"]),
                idle=e["batch_budget"] - q["L"],
                chosen=chosen,
                work_id=v["work_id"] if chosen else None,
                **q,
            )


def tables(events, *, auditor=OnlineAudit):
    seen = set()
    result = {name: [] for name in TABLES}
    key = None
    try:
        for key, group in groupby(events, key=lambda e: e["case_id"]):
            check(isinstance(key, str) and key.strip() and key not in seen, "trial identity")
            seen.add(key)
            stream = list(group)
            observed = {}
            data = trial(stream, audit=lambda trace: audit(trace, observed, auditor))
            # Exports follow actual slot order for simultaneous member rows.
            # Only project after the unmodified event sequence passed audit.
            slots = {q["request_id"]: q["slot"] for q in data["requests"]}
            observed["tokens"].sort(key=lambda q: (q["t_us"], slots[q["request_id"]]))
            data["candidates"].sort(key=lambda q: (q["step"], slots[q["request_id"]]))
            (total,) = data["summary"]
            total["mean_completion_us"] = total["e2e_us_mean"] if total["covered"] else None
            data.update(
                tokens=observed["tokens"], intervals=observed["intervals"], quotes=list(prices(stream))
            )
            for name, rows in data.items():
                result[name].extend(rows)
        check(seen, "no trials")
    except (KeyError, ValueError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"{key!r} invalid online stream ({exc})") from exc
    return result
