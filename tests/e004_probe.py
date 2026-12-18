"""Independent mutations of synthetic serial traces, usable on the old checkout."""
import json

from specsim.e035 import simulate
from specsim.pool_stats import replay


def trials():
    for kind in ("retire", "verdict", "accept", "commit"):
        field = "reason" if kind == "retire" else "branch_id"
        for delete in (False, True):
            events = simulate(method="block", max_depth=1, table={"": "a", "ab": "c"},
                              target="abcd", limit=4)
            e = next(e for e in events if e["event"] == kind and e["round_id"] == 2)
            original = e.pop(field)
            if not delete:
                e[field] = "prefix_conflict" if kind == "retire" else ""
            yield kind, field, original, e.get(field), events
    for value in (True, 1.0, 2.0):
        options = dict(method="ar") if value == 1 else dict(method="step", table={"": "a"})
        events = simulate(target="a", limit=1, **options)
        e = next(e for e in events if e["event"] == "select")
        original, e["rows"] = e["rows"], value
        yield "select", "rows", original, value, events


if __name__ == "__main__":
    for kind, field, original, changed, events in trials():
        try:
            replay(events)
            error = None
        except ValueError as exc:
            error = str(exc)
        print(json.dumps(dict(event=kind, field=field, original=original,
                              changed=changed, error=error), sort_keys=True))
