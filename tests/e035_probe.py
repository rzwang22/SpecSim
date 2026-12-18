"""Synthetic, independently constructed queue and registration probe."""
import json
from itertools import product

from specsim.engine import Engine
from specsim.policy import Plan, Stop, Work
from specsim.verification import GreedyVerifier


def probe(source, target, reverse, witness=0, *, paths=("z",)):
    calls, reads, registrations, events = [], [], [], []
    plan = Plan.empty_request("R")
    plan.initial["R"] = ("a", "z") if source == "initial" else ("a",)
    verifier = GreedyVerifier(target, 2, bonus=False)

    def verify(*args):
        reads.append(engine.env.now)
        return verifier(*args)

    def decide(view):
        if view.prefix:
            return () if view.active else Stop("done")
        if source == "draft" and not view.now_us:
            return Work("D", "D", "init", ("R",), (), "d", token="z", round_id=1)
        actions = [Work(f"V{i}", "V", "q", ("R",), (), "v", round_id=1, verify_paths=p)
                   for i, p in enumerate((("a",), paths))]
        if witness:
            actions.append(Work("W", "D", "q", ("R",), (), "d",
                                parent="a", token="u", round_id=1))
        return tuple(reversed(actions)) if reverse else tuple(actions)

    def cost(work):
        calls.append(work.id)
        return {"D": 2, "W": witness}.get(work.id, 5)

    class Trace(Engine):
        def execute(self, key, duration):
            registrations.append(key)
            yield from super().execute(key, duration)

    engine = Trace("queue", plan, cost, verify, events, policy=decide, limit=2, reverse=reverse)
    error = None
    try:
        engine.run()
    except ValueError as exc:
        error = str(exc)
    return dict(source=source, target=target, reverse=reverse, witness=witness, error=error,
                charged=calls, reads=reads, registrations=registrations,
                prefix=engine.requests["R"].prefix, producer=engine.requests["R"].prefix_producer,
                trace=[[e["t_us"], e["event"], e["work_id"], e.get("path"), e.get("producer"),
                        e.get("reason")] for e in events if e["event"] in
                       ("start", "release", "pending", "accept", "commit", "discard", "cancel")])


if __name__ == "__main__":
    for args in product(("unknown", "initial", "draft"), ("zx", "yx", "ax"), (False, True), (0, 5, 7)):
        print(json.dumps(probe(*args), sort_keys=True))
