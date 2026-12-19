"""Small public, deterministic probes. Run the same source against either checkout."""
import json

from specsim.batch_stats import replay
from specsim.batches import simulate


def pair():
    return [dict(id=c.upper(), limit=1, private_target=c, drafts={"": c}) for c in "pq"]


def block(drafts, depth=3, limit=5, target="abcde"):
    return dict(id="T", method="block", depth=depth, limit=limit,
                drafts=drafts, private_target=target)


def find(events, kind, **fields):
    return next(e for e in events if e["event"] == kind and fields.items() <= e.items())


def move_before(events, work, anchor, phases=("create", "ready", "start")):
    """Move within a tick. Preserve all IDs, timestamps, dependencies and costs."""
    chunk = [e for e in events if e["work_id"] == work and e["event"] in phases]
    assert len(chunk) == len(phases) and all(e["t_us"] == anchor["t_us"] for e in chunk)
    for e in chunk:
        events.remove(e)
    i = events.index(anchor)
    events[i:i] = chunk
    for seq, e in enumerate(events, 1):
        e["seq"] = seq


def mark(e):
    return {k: e[k] for k in ("seq", "t_us", "event", "request_id", "work_id", "members")}


def audit(events, work):
    try:
        calls, _, _, total = replay(events)
    except ValueError as exc:
        return dict(replay="rejected", error=str(exc))
    row = next(c for c in calls if c["work_id"] == work)
    return dict(replay="accepted", inputs=json.loads(row["inputs"]), rows=row["rows"],
                total_rows=total["rows"], drain_us=total["drain_us"])


def generator(items):
    yield from items


def observations():
    for mode in ("single", "serial", "dual", "ar"):
        for form in (list, tuple, iter, generator):
            registrations = []
            events = simulate(form(pair()), mode=mode, m=2, x=1, y=1, registrations=registrations)
            _, _, requests, total = replay(events)
            yield dict(issue="A", mode=mode, form=form.__name__, orders=events[0]["order"], end=mark(events[-1]),
                       commits=[mark(e) | {"prefix": e["prefix"]} for e in events if e["event"] == "commit"],
                       registrations=len(registrations), requests=len(requests), covered=total["covered"],
                       busy_us={s: total[s + "_busy_us"] for s in "DXVY"})

    for work, kind, fields in (("1.A.D", "admit", {}), ("2.A.D", "returned", {}),
                               ("1.A.X", "prepared", {}), ("1.A.Y", "verdict", {"request_id": "Q"})):
        events = simulate(pair(), m=2 if fields else 1, x=1, y=1)
        anchor = find(events, kind, **fields)
        for changed in (False, True):
            if changed:
                move_before(events, work, anchor)
            yield dict(issue="B", moved=changed, predecessor=mark(anchor),
                       launch=[mark(find(events, k, work_id=work)) for k in ("create", "ready", "start")],
                       **audit(events, work))

    for stage, extra in (("X", {}), ("Y", {}), ("X", {"inputs": ["foreign"]}),
                         ("Y", {"rows": 81}), ("D", {"rows": 2}), ("V", {"source": "foreign"})):
        events = simulate(pair(), m=2, x=1, y=1)
        start = find(events, "start", stage=stage)
        start.update(extra)
        yield dict(issue="C", extra=extra, original_source=start.get("source"), start=mark(start),
                   **audit(events, start["work_id"]))

    for spec in (block({}), block({"": "ab"}), block({"": "ab", "abc": "d"}, depth=2),
                 block({"": "ab"}, limit=2)):
        events = simulate([spec])
        _, _, requests, total = replay(events)
        yield dict(issue="D", request=spec, result=requests[0], covered=total["covered"],
                   drain_us=total["drain_us"], D_calls=total["D_calls"], V_calls=total["V_calls"],
                   evidence=[e for e in events if e["event"] in ("draft_read", "gap", "commit")])


if __name__ == "__main__":
    for row in observations():
        print(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
