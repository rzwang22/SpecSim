"""Audit one serial candidate-pool request using its event stream alone."""

import json
from collections import Counter, deque

_ID = ("case_id", "request_id", "round_id")
_NODE = ("node_id", "request_id", "parent_id", "token", "path", "producer", "round_id")
_COUNTS = ("draft_calls", "verify_calls", "draft_busy_us", "verify_busy_us", "misses",
           "partial_drafts", "candidate_nodes", "selected_nodes", "rows", "accepted",
           "unselected", "rejected", "invalid", "corrections", "bonuses", "ar_tokens",
           "output_tokens")
WORK_FIELDS = (*_ID, "work_id", "stage", "resource", "prefix", "parent", "input_nodes",
               "start_us", "release_us", "duration_us", "result", "produced_nodes", "accepted")
NODE_FIELDS = ("case_id", *_NODE, "published_us", "selected", "status")
ROUND_FIELDS = (*_ID, "prefix", "created_us", "budget", "selected", "matched", "extra",
                "reason", "output", *_COUNTS, "last_commit_us", "drain_us", "stop_reason")


def _check(ok, detail):
    if not ok:
        raise ValueError(f"inconsistent pool trace: {detail}")


def _json(values):
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


class _Reader:
    """Consume the serial event grammar. Only physical completion advances time."""

    def __init__(self, events):
        self.events = deque(events)
        self.seq = self.time = 0
        self.identity = {k: self.events[0][k] for k in ("case_id", "request_id")}
        self.work = dict(work_id=None, stage=None, resource=None, round_id=None)
        self.request = self.take("request", prefix="")
        _check(type(self.request["limit"]) is int and self.request["limit"] >= 0
               and isinstance(self.request["prompt"], str)
               and all(type(self.request[k]) is int and self.request[k] > 0
                       for k in ("budget", "max_depth", "capacity")), "request parameters")

    def take(self, kind, **fields):
        e = self.events.popleft()
        self.seq += 1
        _check(e["event"] == kind, f"seq {self.seq} expected {kind}, got {e['event']}")
        _check(type(e["t_us"]) is int, "clock")
        if kind == "complete":
            self.time = e["t_us"]
        expected = self.identity | self.work | fields
        expected.update(seq=self.seq, t_us=self.time,
                        members=[self.identity["request_id"]])
        for key, value in expected.items():
            _check(e[key] == value, f"seq {self.seq} expected {kind}.{key}={value!r}")
        return e


def _publish(log, row, pool, seen, proposal=None):
    source = log.work["work_id"]
    e = log.take("pending", producer=source, reason="initial" if source is None else "draft_complete")
    path, key = e["path"], e["node_id"]
    root = row["prefix"]
    _check(isinstance(key, str) and key and key not in seen, "duplicate or invalid node ID")
    base = log.work.get("branch_id", root)
    _check(isinstance(path, str) and path not in pool and path.startswith(base) and len(path) > len(base)
           and len(path) <= min(log.request["limit"], len(root) + log.request["max_depth"])
           and len(pool) < log.request["capacity"] and "␃" not in path[:-1], "illegal candidate")
    parent = None if path[:-1] == root else pool[path[:-1]]["node_id"]
    _check(e["parent_id"] == parent, "broken parent link")
    node = dict(node_id=key, request_id=row["request_id"], parent_id=parent, token=path[-1],
                path=path, producer=source, round_id=row["round_id"])
    if proposal is not None:
        _check(node == proposal, "publication differs from draft result")
    seen.add(key)
    pool[path] = dict(**node, case_id=row["case_id"], published_us=e["t_us"],
                      selected=False, status="unselected")


def _selection(log, row, pool):
    select = log.take("select", root=row["prefix"], budget=row["budget"])
    ids = select["selected"]
    _check(type(select["rows"]) is int and select["rows"] > 0
           and isinstance(ids, list) and len(set(ids)) == len(ids)
           and 1 + len(ids) == select["rows"] <= row["budget"],
           "duplicate selection or invalid row charge")
    by_id = {node["node_id"]: node for node in pool.values()}
    paths = []
    for key in ids:
        node = by_id[key]
        _check(node["parent_id"] is None or node["parent_id"] in ids, "open selection")
        paths.append(node["path"])
        node.update(selected=True, status="invalid")
    row.update(selected=_json(ids), selected_nodes=len(ids), rows=select["rows"])
    return dict(prefix=row["prefix"], selected=ids, paths=paths)


def _call(log, row, pool, previous, stage):
    # Every event for this physical call must carry the same work and resource.
    create = log.events[0]
    log.work = {k: create[k] for k in ("work_id", "stage", "resource", "batch_id", "deps", "round_id")}
    key, resource = create["work_id"], create["resource"]
    _check(key and resource and key not in previous and create["stage"] in ("D", "V"),
           "work ID or stage")
    if stage:
        _check(stage == create["stage"], "unexpected next work")
    root = row["prefix"]
    remaining = log.request["limit"] - len(root)
    deps = [next(reversed(previous))] if previous else []
    if create["stage"] == "D":
        log.work["branch_id"] = next(reversed(pool)) if pool else root
    log.take("create", round_id=row["round_id"], prefix=root, candidates=list(pool),
             remaining=remaining, deps=deps)
    log.take("ready")
    parent = None
    if create["stage"] == "D":
        parent = create["branch_id"]
        nodes = [{k: n[k] for k in _NODE} for n in pool.values()]
        snapshot = dict(work_id=key, request_id=row["request_id"], round_id=row["round_id"],
                        prompt=log.request["prompt"], prefix=root, parent=parent,
                        depth=min(remaining, log.request["max_depth"]), nodes=nodes)
        inputs = dict(snapshot=snapshot)
        ids = [n["node_id"] for n in nodes]
        label = "draft"
    else:
        inputs = _selection(log, row, pool)
        ids = inputs["selected"]
        label = "verify"
    start = log.take("start", **inputs)
    complete = log.take("complete")
    log.take("release")
    elapsed = complete["t_us"] - start["t_us"]
    _check(type(start["duration_us"]) is int and elapsed > 0 and elapsed == start["duration_us"],
           "duration")
    row[label + "_calls"] += 1
    row[label + "_busy_us"] += elapsed
    row["drain_us"] = complete["t_us"]
    previous[key] = dict(**log.identity, round_id=row["round_id"], work_id=key, resource=resource,
                         stage=create["stage"], prefix=root, parent=parent, input_nodes=_json(ids),
                         start_us=start["t_us"], release_us=complete["t_us"], duration_us=elapsed,
                         produced_nodes="[]", accepted=0)
    return previous[key], inputs


def _verify(log, row, pool, paths):
    # Reconstruct the walk from single-position reads before inspecting verdict.
    children = {}
    for path in paths:
        children.setdefault(path[:-1], set()).add(path)
    cursor, extra, matched = row["prefix"], "", []
    while True:
        token = log.take("target_read", offset=len(cursor))["token"]
        _check(isinstance(token, str) and len(token) <= 1, "target read")
        if not token:
            reason = "target_uncovered"
            break
        siblings = children.get(cursor, set())
        cursor += token
        for other in siblings - {cursor}:
            pool[other]["status"] = "rejected"
        if cursor not in siblings:
            extra = token
            reason = "correction" if siblings else "bonus" if matched else "ar"
            row[{"bonus": "bonuses", "ar": "ar_tokens", "correction": "corrections"}[reason]] = 1
            break
        matched.append(cursor)
        if token == "␃" or len(cursor) == log.request["limit"]:
            reason = "accepted"
            break

    root = row["prefix"]
    log.take("verdict", branch_id=root, matched=matched, extra=extra, reason=reason)
    for path in matched:
        node = pool[path]
        log.take("accept", branch_id=root, path=path, token=path[-1],
                 node_id=node["node_id"], producer=node["producer"])
        node["status"] = "accepted"
    output = cursor[len(row["prefix"]):]
    if output:
        log.take("commit", branch_id=root, tokens=list(output), prefix=cursor, reason=reason)
        row["last_commit_us"] = log.time
    row.update(reason=reason, extra=extra, matched=_json([pool[p]["node_id"] for p in matched]),
               output=output, output_tokens=len(output))
    return len(matched)


def _round(log, number, root, works, seen):
    row = dict(**log.identity, **dict.fromkeys(_COUNTS, 0), round_id=number, prefix=root,
               created_us=log.time, budget=log.request["budget"], selected="[]", matched="[]",
               output="", extra="", last_commit_us=None, stop_reason=None)
    pool = {}
    if number == 1:
        while log.events[0]["event"] == "pending":
            _publish(log, row, pool, seen)
    stage = "V" if pool else None
    while True:
        work, inputs = _call(log, row, pool, works, stage)
        if work["stage"] == "V":
            _check(not row["misses"] or not inputs["paths"], "miss requires AR")
            work["accepted"] = _verify(log, row, pool, inputs["paths"])
            work["result"] = row["reason"]
            break
        result = log.take("draft_read", **inputs)
        status, nodes = result["status"], result["nodes"]
        _check(status in ("hit", "miss", "draft_uncovered") and isinstance(nodes, list)
               and bool(nodes) == (status == "hit") and type(result["more"]) is bool,
               "draft outcome")
        work.update(result=status, produced_nodes=_json([n["node_id"] for n in nodes]))
        for node in nodes:
            _publish(log, row, pool, seen, node)
        if result["more"]:
            _check(len(nodes) == 1 and nodes[0]["token"] != "␃"
                   and len(nodes[0]["path"]) < len(root) + inputs["snapshot"]["depth"]
                   and len(pool) < log.request["capacity"], "invalid continuation")
        if status == "draft_uncovered":
            row["reason"] = status
            break
        row["misses"] += int(status == "miss")
        stage = "D" if result["more"] else "V"

    confirmed = root + row["output"]
    remaining = set(pool)
    for _ in pool:
        e = log.take("retire")
        path = e["path"]
        _check(path in remaining and pool[path]["node_id"] == e["node_id"]
               and pool[path]["producer"] == e["producer"], "retired node")
        if row["reason"] == "draft_uncovered":
            expected = "request_stopped"
        elif confirmed.startswith(path):
            expected = "resolved"
        elif path.startswith(confirmed):
            expected = "round_closed"
        else:
            expected = "prefix_conflict"
        _check(e["reason"] == expected, "retirement reason")
        remaining.remove(path)
    row["candidate_nodes"] = len(pool)
    produced = Counter()
    for node in pool.values():
        row[node["status"]] += 1
        source = node["producer"]
        if source is not None:
            produced[source] += 1
            works[source]["accepted"] += int(node["status"] == "accepted")
    row["partial_drafts"] = sum(0 < works[key]["accepted"] < count for key, count in produced.items())
    return row, pool.values()


def _replay(log):
    works, nodes, rounds, seen = {}, [], [], set()
    output, last_commit = "", None
    reason = "limit" if not log.request["limit"] else None
    while not reason:
        row, new = _round(log, len(rounds) + 1, output, works, seen)
        rounds.append(row)
        nodes.extend(new)
        output += row["output"]
        if row["output"]:
            last_commit = row["last_commit_us"]
        if row["reason"] in ("draft_uncovered", "target_uncovered"):
            reason = row["reason"]
        elif output.endswith("␃"):
            reason = "eos"
        elif len(output) == log.request["limit"]:
            reason = "limit"
        row["stop_reason"] = reason
    log.work = dict(work_id=None, stage=None, resource=None, round_id=None)
    log.take("stop", prefix=output, reason=reason)
    _check(not log.events, "events after stop")
    counts = {field: sum(row[field] for row in rounds) for field in _COUNTS}
    total = dict(**log.identity, **counts, output=output, last_commit_us=last_commit,
                 drain_us=log.time, stop_reason=reason)
    return list(works.values()), nodes, rounds, total


def replay(events):
    """Return audited physical works, logical nodes, rounds and request totals."""
    try:
        return _replay(_Reader(events))
    except (IndexError, KeyError, TypeError) as exc:
        raise ValueError(f"malformed or incomplete pool trace: {exc}") from exc
