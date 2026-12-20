"""Input-side checks on actual sequence numbers, independent of production replay.

Check identity before joins can hide an extra field, and edges before tables
can lose within-tick order. The input oracle separately checks values and fees.
"""

from collections import defaultdict
from itertools import groupby

from experiments.E006.ledger import encoded

SNAPSHOT = "work_id request_id round_id prompt prefix parent depth nodes"
NODE = "request_id round_id path token node_id parent_id producer score"
PICK = "request_id round_id producer node_id path score phase"
ALLOCATION = (
    "request_id round_id producer root cap goal phase_cap candidates selected "
    "rows score phase_left final_left"
)
VERIFY = "request_id prefix producer remaining budget round_id paths selected rows"
TRANSFER = "request_id selected"
INTEGERS = set(
    "round_id depth score phase goal phase_cap cap rows phase_left final_left remaining budget".split()
)


def fail(e, detail):
    work = e.get("work_id") or e.get("producer") or e.get("source") or e.get("verification")
    raise ValueError(
        f"seq {e.get('seq')} step {e.get('step')} request {e.get('request_id')!r} "
        f"work {work!r} {e.get('event')} {detail}"
    )


def require(e, condition, detail):
    if not condition:
        fail(e, detail)


def fields(e, **expected):
    for key, value in expected.items():
        require(e, key in e and encoded(e[key]) == encoded(value), f"invalid {key}")


def nested(e, name, schema):
    items = [e[name]] if name == "snapshot" else e[name]
    require(e, isinstance(items, list), f"{name} must be an array")
    keys = set(schema.split())
    for i, item in enumerate(items):
        where = f"{name}[{i}]"
        require(e, isinstance(item, dict), f"{where} must be an object")
        where += f" request {item.get('request_id')!r}"
        if item.keys() != keys:
            fail(e, f"{where} fields {sorted(item.keys() ^ keys)}")
        for key in keys & INTEGERS:
            require(e, type(item[key]) is int, f"{where}.{key} expected integer")
        for key in keys & {"selected", "paths", "candidates", "nodes"}:
            require(
                e,
                isinstance(item[key], list) and all(isinstance(v, str) for v in item[key]),
                f"{where}.{key} invalid list",
            )
        for key in keys - INTEGERS - {"selected", "paths", "candidates", "nodes"}:
            if key == "parent_id" or (key == "producer" and schema == VERIFY):
                if item[key] is None:
                    continue
            require(e, isinstance(item[key], str), f"{where}.{key} expected string")


def envelope(e):
    kind, stage, r = e["event"], e["stage"], e["request_id"]
    if kind in ("arrival", "enqueue", "admit", "stop", "recycle", "discard"):
        fields(
            e, work_id=None, stage=None, deps=[], branch_id=None, batch_id=None, resource=None, members=[r]
        )
    if kind == "draft_read":
        nested(e, "snapshot", SNAPSHOT)
        nested(e, "nodes", NODE)
    elif kind == "select":
        nested(e, "picks", PICK)
        nested(e, "allocations", ALLOCATION)
    elif kind == "sent" or (kind == "start" and stage == "X"):
        nested(e, "payload", TRANSFER)
    elif kind == "start" and stage in ("D", "V"):
        nested(e, "inputs", SNAPSHOT if stage == "D" else VERIFY)


def precedes(a, b):
    if a["seq"] >= b["seq"]:
        fail(b, f"must follow {a['event']} seq {a['seq']} request {a['request_id']!r}")


def one(events, anchor, kind):
    if len(events) != 1:
        fail(events[-1] if events else anchor, f"expected exactly one {kind}, got {len(events)}")
    return events[0]


def step_edges(group, ar):
    index = defaultdict(list)
    local = defaultdict(list)
    jobs = {}
    for e in group:
        k, r = e["event"], e["request_id"]
        index[k].append(e)
        local[k, r].append(e)
        if k == "create":
            jobs[e["stage"]] = e
    start = one(index["step"], group[0], "step")
    owner = jobs.get("V" if ar else "D")
    require(start, owner is not None, "missing first work")
    members = owner["members"]
    if not ar:
        gaps = [e for e in index["gap"] if e["stage"] == "D"]
        draft = {}
        release = one([e for e in index["release"] if e["stage"] == "D"], owner, "D release")
        for r in members:
            read = draft[r] = one(local["draft_read", r], owner, f"draft_read for {r!r}")
            pending = local["pending", r]
            fields(read, t_us=release["t_us"])
            published = set()
            for item in pending:
                precedes(read, item)
                fields(item, t_us=read["t_us"])
                parent = item["parent_id"]
                require(item, parent is None or parent in published, "pending before parent")
                published.add(item["node_id"])
        if gaps:
            require(
                gaps[0],
                not index["prepared"] and not index["select"] and set(jobs) == {"D"},
                "draft gap cannot prepare, select or continue",
            )
            for gap in gaps:
                precedes(draft[gap["request_id"]], gap)
            cleanup = index["discard"] + [
                e for e in index["stop"] if e["reason"] in ("draft_uncovered", "scenario_uncovered")
            ]
            for event in index["arrival"] + cleanup:
                for prior in index["draft_read"] + index["pending"] + gaps:
                    if prior["t_us"] == event["t_us"]:
                        precedes(prior, event)
            for item in index["discard"]:
                r = item["request_id"]
                precedes(draft[r], item)
                for node in local["retire", r]:
                    precedes(item, node)
                    fields(node, branch_id=draft[r]["branch_id"])
            return
        prepared = one(index["prepared"], owner, "prepared")
        for item in index["draft_read"] + index["pending"]:
            precedes(item, prepared)
            fields(prepared, t_us=item["t_us"])
        select = one(index["select"], owner, "select")
        precedes(prepared, select)
        sent = one(index["sent"], owner, "sent")
        precedes(select, jobs.get("X", sent))
        precedes(sent, jobs["V"])

    sync = one(index["sync"], owner, "sync")
    barrier = sync
    if not ar:
        barrier = one(index["returned"], owner, "returned")
        precedes(barrier, sync)
    for r in members:
        reads = local["target_read", r]
        verdict = one(local["verdict", r], sync, f"verdict for {r!r}")
        require(verdict, bool(reads), "no target read")
        for read in reads:
            precedes(read, verdict)
        tail = verdict
        for gap in local["gap", r]:
            precedes(verdict, gap)
            tail = gap
        precedes(tail, jobs.get("Y", barrier))
        last = sync
        for item in local["accept", r] + local["commit", r]:
            precedes(last, item)
            last = item
        for item in local["retire", r]:
            precedes(last, item)
        # A target gap can end a member without any visible token this step.
        for stop in local["stop", r]:
            precedes(sync, stop)
    for item in index["commit"] + index["accept"] + index["retire"]:
        fields(item, t_us=sync["t_us"])


def missing_callback(stream, read, node, kind):
    """Point to an existing barrier, never to an invented missing sequence number."""
    r, step = read["request_id"], read["step"]
    synced = False
    for event in stream[read["seq"]:]:
        k = event["event"]
        if k in ("step", "end") or (k == "stop" and event["request_id"] == r):
            break
        if kind == "pending" and k in ("prepared", "select", "discard", "arrival", "stop"):
            break
        if kind == "retire" and (k == "admit" or (synced and k == "arrival")):
            break
        if k == "sync":
            synced = True
    else:
        event = stream[-1]
    fail(event, f"missing {kind} for step {step} request {r!r} producer {read['work_id']!r} "
                f"node {node['node_id']!r} path {node['path']!r}")


def validate(stream, ar):
    """Edges across request lifetimes and global barriers, not a total order."""
    by_request = defaultdict(lambda: defaultdict(list))
    at = defaultdict(lambda: defaultdict(list))
    seen_nodes = {}
    outstanding = {"pending": {}, "retire": {}}
    jobs = {}
    for i, e in enumerate(stream, 1):
        try:
            fields(e, seq=i)
            envelope(e)
            k, r = e["event"], e["request_id"]
            if k == "create":
                jobs[e["step"], e["stage"]] = e
            elif e["work_id"] is not None:
                job = jobs.get((e["step"], e["stage"]))
                require(e, job is not None, "unregistered work")
                fields(e, **{key: job[key] for key in ("work_id", "batch_id", "members", "resource", "deps")})
            if k == "gap":
                fields(e, branch_id=None)
            by_request[r][k].append(e)
            at[e["t_us"]][k].append(e)
            if k == "draft_read":
                for node in e["nodes"]:
                    key = (r, node["node_id"])
                    require(
                        e, node["node_id"].strip() and key not in seen_nodes, "duplicate or blank node_id"
                    )
                    seen_nodes[key] = (e, node)
                    for callbacks in outstanding.values():
                        callbacks[key] = (e, node)
            elif k in outstanding:
                key = r, e["node_id"]
                require(e, key in seen_nodes, f"undeclared node {key[1]!r} for this request")
                read, node = seen_nodes[key]
                label = f"producer {read['work_id']!r} node {key[1]!r}"
                require(e, key in outstanding[k], f"duplicate {k} for {label}")
                expected = dict(step=read["step"], producer=read["work_id"], path=node["path"])
                if k == "pending":
                    expected.update(parent_id=node["parent_id"], score=node["score"])
                else:
                    expected.update(round_id=node["round_id"])
                for field, value in expected.items():
                    require(e, field in e and encoded(e[field]) == encoded(value),
                            f"invalid {field} for {label}")
                del outstanding[k][key]
        except (TypeError, KeyError, IndexError) as exc:
            fail(e, f"malformed identity or nested field {exc}")

    for kind, callbacks in outstanding.items():
        for read, node in callbacks.values():
            missing_callback(stream, read, node, kind)

    for r, events in by_request.items():
        if r is None:
            continue
        arrival = one(events["arrival"], next(iter(events.values()))[0], "arrival")
        stop = one(events["stop"], arrival, "stop")
        precedes(arrival, stop)
        if not arrival["limit"]:
            fields(stop, t_us=arrival["t_us"], reason="limit", prefix="")
            require(stop, set(events) == {"arrival", "stop"}, "zero allowance has work")
            continue
        queued = one(events["enqueue"], arrival, "enqueue")
        precedes(arrival, queued)
        precedes(queued, stop)
        if events["admit"]:
            admission = one(events["admit"], queued, "admit")
            precedes(queued, admission)
            precedes(admission, stop)
            precedes(stop, one(events["recycle"], stop, "recycle"))
        for kind in (
            "draft_read",
            "pending",
            "target_read",
            "verdict",
            "gap",
            "accept",
            "commit",
            "retire",
            "discard",
        ):
            for e in events[kind]:
                precedes(e, stop)
        for step, commits in groupby(events["commit"], key=lambda e: e["step"]):
            one(list(commits), stop, "commit per request per step")
    for events in at.values():
        # Even when there is a free slot and no new arrival, the entire
        # previous batch must have settled before admission or abort cleanup.
        settled = events["sync"] + events["accept"] + events["commit"]
        settled += [e for e in events["retire"] if e["work_id"] is not None]
        settled += [
            e for e in events["recycle"]
            if by_request[e["request_id"]]["stop"][0]["reason"] not in ("scenario_uncovered", "draft_uncovered")
        ]
        for arrival in events["arrival"]:
            for e in events["release"] + settled:
                precedes(e, arrival)
        # Gap cleanup observes terminal arrivals and zero-allowance stops first.
        terminal = (
            events["arrival"]
            + events["enqueue"]
            + [e for e in events["stop"] if not by_request[e["request_id"]]["arrival"][0]["limit"]]
        )
        for stop in events["stop"] + events["discard"]:
            if stop["reason"] in ("draft_uncovered", "scenario_uncovered"):
                for e in terminal + settled:
                    precedes(e, stop)
        for event in events["admit"] + events["step"]:
            for e in events["arrival"] + events["enqueue"] + events["recycle"] + settled:
                precedes(e, event)
    for number, group in groupby(stream, key=lambda e: e["step"]):
        if number:
            block = list(group)
            try:
                step_edges(block, ar)
            except (KeyError, TypeError, IndexError) as exc:
                fail(block[0], f"invalid work or member reference {exc}")
