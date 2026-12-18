"""Replay single-request windows. Inputs are events only, never the target tape."""

import json

from .stats import overlap_us, summarize


_COUNTS = ("draft_calls", "drafted", "verify_calls", "output_tokens", "accepted",
           "ar_tokens", "corrections", "bonuses", "rejected", "reused", "invalid_drafts",
           "invalid_draft_us", "invalid_tail_us", "overlap_us", "draft_busy_us",
           "verify_busy_us", "draft_wait_us", "verify_wait_us", "queue_us",
           "anchor_reuses", "rejected_draft_us", "reuse_wait_us")

# Define the export schema even when no request creates a window.
WINDOW_FIELDS = ("case_id", "request_id", *_COUNTS, "output", "drain_us", "last_commit_us",
                 "stop_reason", "stop_us", "round_id", "mode", "prefix", "created_us",
                 "draft", "compared", "retained", "sources", "anchor_source", "invalid_sources")


def _costs(row, events, output):
    """Charge jobs to their original window even if invalidated much later."""
    ready, starts, invalid = {}, {}, {}
    intervals = {"D": [], "V": []}
    for event in events:
        kind, key, t = event["event"], event["work_id"], event["t_us"]
        if kind == "ready":
            ready[key] = t
        elif kind == "start":
            starts[key] = event
            row["queue_us"] += t - ready[key]
        elif kind == "release":
            intervals[event["stage"]].append((starts[key]["t_us"], t))
            row["drain_us"] = t
        elif kind == "invalidate_work":
            if key in invalid:
                raise ValueError(f"duplicate invalidation of {key}")
            invalid[key] = t

    # A rejected candidate's parent is still valid. Only a descendant's
    # input conflicts with the final committed path. Check this retrospectively.
    for key, job in starts.items():
        if job["stage"] != "D":
            continue
        parent = job["branch_id"]
        conflict = not (output.startswith(parent) or parent.startswith(output))
        if conflict != (key in invalid):
            raise ValueError(f"inconsistent invalidation of {key}")
    for event in events:
        key = event["work_id"]
        if event["event"] == "release" and key in invalid:
            a, b = starts[key]["t_us"], event["t_us"]
            row["invalid_drafts"] += 1
            row["invalid_draft_us"] += b - a
            row["invalid_tail_us"] += max(0, b - max(a, invalid[key]))

    drafts, forwards = intervals["D"], intervals["V"]
    row["draft_calls"], row["verify_calls"] = len(drafts), len(forwards)
    row["draft_busy_us"] = sum(b - a for a, b in drafts)
    row["verify_busy_us"] = sum(b - a for a, b in forwards)
    row["overlap_us"] = overlap_us(drafts, forwards)
    # Only a two-sided synchronous barrier creates this wait. ASYNC has
    # no barrier. Resource contention (including a restart) is queue_us.
    if row["mode"] in ("PRE", "POST") and drafts and forwards:
        delta = drafts[-1][1] - forwards[-1][1]
        row["draft_wait_us"] = max(0, -delta)
        row["verify_wait_us"] = max(0, delta)


def _decision(row, events, produced, used):
    """Infer the verdict from the compared chain and the actual commit."""
    def select(kind):
        return [e for e in events if e["event"] == kind]

    commits, verdicts, comparisons = select("commit"), select("verdict"), select("compare")
    if not verdicts and row["stop_reason"] == "draft_uncovered" and not (comparisons or commits):
        return
    verdict, = verdicts
    compare, = comparisons
    if commits:
        commit, = commits
        row["output"] = "".join(commit["tokens"])
        row["last_commit_us"] = commit["t_us"]
    output = row["output"]
    row["output_tokens"] = len(output)

    # Reconstruct the eligible chain independently of the comparison log.
    # Only a synchronous window can compare one position beyond V's input.
    forward, = (e for e in select("start") if e["stage"] == "V")
    eligible = list(forward["bindings"])
    if row["mode"] in ("PRE", "POST"):
        first = next((e for e in select("result") if e["stage"] == "D"), None)
        if first is not None:
            eligible.append(dict(path=first["path"], producer=first["work_id"]))
        if verdict["t_us"] != row["drain_us"]:
            raise ValueError("decision outside the synchronization point")
    if compare["bindings"] != eligible[:len(output)]:
        raise ValueError("comparison disagrees with available candidates")

    matched, sources = [], []
    for i, binding in enumerate(compare["bindings"]):
        key, path = binding["producer"], binding["path"]
        origin = produced.get(key)
        if (origin is None or origin["seq"] >= compare["seq"] or origin["path"] != path
                or key in used or i >= len(output) or path[:-1] != row["prefix"] + output[:i]):
            raise ValueError(f"inconsistent comparison of {path} from {key}")
        used.add(key)
        number = origin["round_id"]
        sources.append([key, number, row["round_id"]])
        row["compared"] += path[-1]
        if path[-1] == output[i]:
            matched.append(path)
            if number is not None and number != row["round_id"]:
                row["reused"] += 1
        elif i != len(output) - 1:
            raise ValueError("comparison continued past a mismatch")
    row["sources"] = sources
    row["accepted"] = len(matched)
    row["rejected"] = len(sources) - len(matched)
    extra = output[len(matched):]
    if row["rejected"]:
        row["corrections"] = 1
        reason = "correction"
    elif extra and row["mode"] == "AR" and not matched:
        row["ar_tokens"] = 1
        reason = "ar"
    elif extra and row["mode"] == "SD" and matched:
        row["bonuses"] = 1
        reason = "bonus"
    elif extra:
        raise ValueError("unexpected extra token")
    else:
        # An incomplete comparison implies a missing target even if ASYNC
        # also lost its draft on the same tick. SD may lack just the bonus.
        gap = len(matched) < len(eligible) or row["stop_reason"] == "target_uncovered"
        reason = "target_uncovered" if gap else "accepted"
    if (len(extra) > 1 or verdict["reason"] != reason or verdict["matched"] != matched
            or verdict["extra"] != extra or [e["path"] for e in select("accept")] != matched
            or (commits and commit["reason"] != reason)):
        raise ValueError(f"inconsistent decision in window {row['round_id']}")


def _reuse_waits(rows, events, produced):
    """Charge a cross-window wait on actual binding, even without a comparison."""
    commits, bound = {}, set()
    for event in events:
        if event["event"] == "commit":
            commits[event["prefix"]] = event["t_us"]
        if (event["event"] != "start" or event["stage"] != "V"
                or event["mode"] != "ASYNC"):
            continue
        for binding in event["bindings"]:
            producer = binding["producer"]
            if producer is None or producer in bound:
                continue
            draft = produced.get(producer)
            path = binding["path"]
            if not draft or draft["path"] != path or draft["seq"] >= event["seq"]:
                raise ValueError("unavailable draft at verification start")
            origin = draft["round_id"]
            if origin < event["round_id"]:
                parent = path[:-1]
                if parent != event["prefix"] or parent not in commits:
                    raise ValueError("unconfirmed parent at verification start")
                rows[origin - 1]["reuse_wait_us"] += abs(draft["t_us"] - commits[parent])
                bound.add(producer)


def _link_windows(rows, groups, produced):
    """Link confirmed context, rejected proposals and invalidated descendants."""
    triggers = {e["work_id"]: e for group in groups.values() for e in group
                if e["event"] == "verdict"}
    confirmed, starts, invalid = {}, {}, set()
    for row in rows:
        number = row["round_id"]
        losses = []
        for event in groups[number]:
            key, kind = event["work_id"], event["event"]
            if kind == "start":
                starts[key] = event["t_us"]
                if row["mode"] == "POST" and event["stage"] == "V":
                    anchor = event["prefix_producer"]
                    if (anchor not in confirmed or produced[anchor]["path"] != row["prefix"]
                            or confirmed[anchor] != number - 1):
                        raise ValueError("POST context lacks a confirmed head")
                    row["anchor_reuses"] = 1
                    row["anchor_source"] = json.dumps(
                        [anchor, produced[anchor]["round_id"], confirmed[anchor], number])
            elif kind == "invalidate_work":
                trigger = triggers.get(event["trigger"])
                if not trigger or trigger["t_us"] != event["t_us"]:
                    raise ValueError("invalidation requires a simultaneous verdict")
                losses.append([key, number, trigger["round_id"]])
                invalid.add(key)
        row["invalid_sources"] = json.dumps(losses, separators=(",", ":"))
        for i, (key, origin, _) in enumerate(row["sources"]):
            if key is None:  # synthetic initial proposal, never charged
                continue
            if key in invalid:
                raise ValueError("a compared proposal is not an invalid descendant")
            source = rows[origin - 1]
            if i < row["accepted"]:
                confirmed[key] = number
            else:
                source["rejected_draft_us"] += produced[key]["t_us"] - starts[key]


def summarize_windows(events):
    """Return flat window increments and a request total. All times are in µs."""
    events = list(events)
    replay = summarize(events)
    stop, = (e for e in events if e["event"] == "stop")
    (rid, output), = replay["outputs"].items()
    if output != stop["prefix"] or replay["pending"][rid]:
        raise ValueError("inconsistent stopped request")
    identity = dict(case_id=replay["case_id"], request_id=rid)
    groups, produced = {}, {}
    for event in events:
        if event["event"] == "result" and event["stage"] == "D":
            produced[event["work_id"]] = event
        elif event["event"] == "pending" and event["work_id"] is None:
            produced[None] = event
        if event["round_id"] is not None:
            groups.setdefault(event["round_id"], []).append(event)

    rows, used = [], set()
    for number, group in groups.items():
        first = group[0]
        if first["event"] != "create" or number != len(rows) + 1:
            raise ValueError("invalid window start")
        final = number == len(groups)
        draft = "".join(e["path"][-1] for e in group if e["event"] == "result"
                        and e["stage"] == "D" and e["path"])
        retained = "".join(e["path"][-1] for e in group if e["event"] == "retain")
        row = dict(identity, **dict.fromkeys(_COUNTS, 0), output="", drain_us=0, last_commit_us=None,
                   stop_reason=stop["reason"] if final else None, stop_us=stop["t_us"] if final else None,
                   round_id=number, mode=first["mode"], prefix=first["prefix"], created_us=first["t_us"],
                   draft=draft, compared="", retained=retained, sources=[],
                   anchor_source="[]", invalid_sources="[]")
        row["drafted"] = len(draft)
        _costs(row, group, output)
        _decision(row, group, produced, used)
        rows.append(row)

    _link_windows(rows, groups, produced)
    _reuse_waits(rows, events, produced)
    for row in rows:
        row["sources"] = json.dumps(row["sources"], separators=(",", ":"))
    total = {field: sum(r[field] for r in rows) for field in _COUNTS}
    total = identity | total
    total.update(output=output, drain_us=replay["drain_us"],
                 last_commit_us=replay["last_commit_us"], stop_reason=stop["reason"], stop_us=stop["t_us"])
    if any(total[k] != replay[k] for k in _COUNTS if k in replay):
        raise ValueError("window accounting disagrees with request totals")
    return rows, total
