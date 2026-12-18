"""Replay one case from its ordered event stream, without the simulator or inputs."""

from collections import Counter
from collections.abc import Iterable

Interval = tuple[int, int]


def _union(intervals: Iterable[Interval]) -> list[Interval]:
    merged = []
    for start, end in sorted(intervals):
        if end < start:
            raise ValueError("negative interval")
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        else:
            left, right = merged[-1]
            merged[-1] = left, max(right, end)
    return merged


def overlap_us(draft: Iterable[Interval], verify: Iterable[Interval]) -> int:
    """Measure intersection of the two unions of half-open intervals."""
    d, v = _union(draft), _union(verify)
    total = i = j = 0
    while i < len(d) and j < len(v):
        a, b = d[i]
        c, e = v[j]
        total += max(0, min(b, e) - max(a, c))
        if b <= e:
            i += 1
        else:
            j += 1
    return total


def summarize(events: Iterable[dict]) -> dict:
    """Reconstruct device costs, logical outcomes and tree accounting for one case."""
    case_id = last_commit = None
    drain = previous = 0
    outputs, pending, accepted = {}, {}, {}
    starts, completed, released, invalid = {}, {}, {}, {}
    resource_owners = {}
    busy = Counter()
    intervals = {"D": [], "V": []}
    tree = dict.fromkeys(("candidate_nodes", "selected_nodes", "budget_rows",
                          "rows_by_request", "logical_rows", "physical_rows"))

    for seq, row in enumerate(events, start=1):
        t, event = row["t_us"], row["event"]
        request, work = row["request_id"], row["work_id"]
        if seq == 1:
            case_id = row["case_id"]
        if row["case_id"] != case_id or row["seq"] != seq or t < previous:
            raise ValueError(f"inconsistent event stream at seq {seq}")
        previous = t

        if event == "request":
            if request in outputs:
                raise ValueError(f"duplicate request {request}")
            outputs[request], pending[request], accepted[request] = "", set(), 0
        elif event in ("pending", "staged"):
            pending[request].add(row["path"])
        elif event == "retire":
            pending[request].remove(row["path"])
        elif event == "accept":
            accepted[request] += 1
        elif event == "commit":
            outputs[request] += "".join(row["tokens"])
            if outputs[request] != row["prefix"]:
                raise ValueError(f"prefix mismatch for {request} at seq {seq}")
            last_commit = t
        elif event == "select":
            if tree["selected_nodes"] is not None:
                raise ValueError("multiple tree selections in one case")
            tree["selected_nodes"] = sum(map(len, row["selection"].values()))
            for name in tree:
                if name != "selected_nodes":
                    tree[name] = row[name]
        elif event == "start":
            resource = row["resource"]
            if work in starts or resource in resource_owners:
                raise ValueError(f"duplicate start or occupied resource for {work}")
            starts[work] = t
            resource_owners[resource] = work
        elif event == "complete":
            if work not in starts or work in completed:
                raise ValueError(f"unexpected completion for {work}")
            completed[work] = t
        elif event == "release":
            resource = row["resource"]
            if resource_owners.get(resource) != work or completed.get(work) != t:
                raise ValueError(f"unexpected release for {work}")
            del resource_owners[resource]
            released[work] = drain = t
            busy[resource] += t - starts[work]
            intervals[row["stage"]].append((starts[work], t))
        elif event == "invalidate_work":
            invalid.setdefault(work, t)

    if case_id is None:
        raise ValueError("empty event stream")
    if resource_owners:
        raise ValueError(f"missing release for {list(resource_owners.values())}")

    # A verdict may invalidate a result that has already left its device.
    wasted = tail = 0
    for work, when in invalid.items():
        wasted += released[work] - starts[work]
        tail += max(0, released[work] - max(starts[work], when))

    suffixes = {}
    for request, paths in pending.items():
        prefix = outputs[request]
        if any(not p.startswith(prefix) or p == prefix for p in paths):
            raise ValueError(f"stale candidate for {request}")
        suffixes[request] = sorted(p[len(prefix):] for p in paths)

    return {
        "case_id": case_id,
        "drain_us": drain,
        "last_commit_us": last_commit,
        "draft_busy_us": sum(b - a for a, b in intervals["D"]),
        "verify_busy_us": sum(b - a for a, b in intervals["V"]),
        "busy_by_resource_us": dict(busy),
        "overlap_us": overlap_us(intervals["D"], intervals["V"]),
        "invalid_draft_us": wasted,
        "invalid_tail_us": tail,
        "verify_calls": len(intervals["V"]),
        **tree,
        "accepted": sum(accepted.values()),
        "accepted_by_request": accepted,
        "output_tokens": sum(map(len, outputs.values())),
        "outputs": outputs,
        "pending": suffixes,
    }
