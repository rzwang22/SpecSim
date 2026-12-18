"""Run every formal configuration through the public entry point."""
import json
from pathlib import Path


def test_formal_cases_and_ar():
    from specsim.e004 import trials

    data = json.loads(Path("experiments/E004/cases.json").read_text())
    streams = {}
    for case, mode, events, registration in trials(data):
        assert (case, mode) not in streams
        streams[case, mode] = events
        assert len(registration) == sum(e["event"] == "start" for e in events)
    assert len(streams) >= 30
    for (case, mode), events in streams.items():
        if mode not in ("serial", "dual") or not events[-1]["covered"]:
            continue
        def outputs(stream):
            return {e["request_id"]: (e["prefix"], e["reason"]) for e in stream
                    if e["event"] == "stop"}
        assert outputs(events) == outputs(streams[case, "ar"])
        assert [e["slots"] for e in events if e["event"] == "step"] == [
            e["slots"] for e in streams[case, "serial"] if e["event"] == "step"]
