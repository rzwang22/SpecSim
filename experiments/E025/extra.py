"""Ad hoc fault sweep. Execute from the desired E025 checkout, no model needed."""

from collections import Counter
from itertools import product


if not __debug__:
    raise RuntimeError("checks require assertions")

from experiments.E023.population import config
from experiments.E025.engine import simulate
from experiments.E025.ledger import replay


def sweep():
    counts = Counter()
    observed = Counter()
    for rule, owner, end, kind in product(
        ("A", "L", "IT"),
        range(4),
        (0, 1, 2, 5, 11),
        ("gap", "draft", "eos", "zero"),
    ):
        args = config("1111", rule, "fault")
        request = args["requests"][owner]
        rid = request["id"]
        if kind == "gap":
            request["private_target"] = request["private_target"][:end]
        elif kind == "eos":
            request["private_target"] = request["private_target"][:end] + "␃"
        elif kind == "zero":
            request["limit"] = 0
        else:
            args["source"].first.pop((rid, request["private_target"][:end]))
        identity = (rule, rid, end, kind)
        raw = simulate(args)
        result = replay(raw)
        events = raw["events"]
        paid = sum(e["duration_us"] for e in events if e["event"] == "start")
        assert result["ticks"] == paid, identity
        for event in events:
            if event["event"] != "stop":
                continue
            subject = event["request_id"]
            updates = [e["kv"] for e in events if e["event"] == "commit" and e["request_id"] == subject]
            assert event["kv"]["release"] == (updates[-1]["after"] if updates else 0), identity
            assert event["kv"]["version"] == len(updates), identity
            if subject == rid:
                observed[kind, event["reason"]] += 1
        counts[kind] += 1
    assert sum(counts.values()) == sum(observed.values()) == 240
    print("E025 B extra checks", sum(counts.values()), dict(counts))
    print("Actual stop reasons", dict(observed))


if __name__ == "__main__":
    sweep()
