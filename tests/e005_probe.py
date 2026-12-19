"""Minimal E004 replay mutations. Does not depend on E005 code."""
import json

from e004_r1_probe import block, find, pair
from specsim.batch_stats import replay
from specsim.batches import simulate


def mutations():
    for event in ("scenario", "step", "sent", "returned", "sync", "swap", "end"):
        events = simulate(pair(), mode="dual", x=1, y=1)
        e = find(events, event)
        e.update(request_id="P", members=["P"])
        yield event, "owner", [e], events
    for stage in "DXVY":
        for value in (True, 1.0):
            events = simulate(pair(), mode="dual", x=1, y=1)
            rows = [e for e in events if e["work_id"] == "1.A." + stage
                    and e["event"] in ("create", "ready", "start", "complete", "release")]
            assert len(rows) == 5
            for e in rows:
                e["step"] = value
            yield stage, type(value).__name__, rows, events


if __name__ == "__main__":
    for name, change, rows, events in mutations():
        try:
            replay(events)
            error = None
        except ValueError as exc:
            error = str(exc)
        print(json.dumps(dict(name=name, change=change, seq=[r["seq"] for r in rows],
                              t_us=rows[0]["t_us"], error=error), sort_keys=True))
    for spec in (block({"": "ab"}), block({"": "abc", "abcd": "e"}, limit=6, target="abcdef"),
                 block({}), block({"": "abc"}, target="a")):
        events = simulate([spec])
        print(json.dumps(dict(spec=spec, gap=find(events, "gap"), request=replay(events)[2][0]),
                         sort_keys=True))
