"""Reconstruct the four E003-R1 boundaries against either version of specsim."""

import csv
import io
import json
from contextlib import redirect_stdout
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from specsim.decode import DraftTable
from specsim.e001 import encode
from specsim.e003 import run
from specsim.engine import Engine
from specsim.parallel import WindowPolicy, micro
from specsim.policy import Plan, Stop, Work
from specsim.stats import summarize
from specsim.verification import GreedyVerifier
from specsim.windows import summarize_windows


def instrument(policy, target, table, d, v, reverse, initial=()):
    """Observe real accesses, registration and callbacks without changing scheduling."""
    plan = Plan.empty_request("R")
    plan.initial["R"] = initial
    audit = dict(target_reads=[], draft_reads=[], charged=[], registered=[], observations=[])

    class Target(str):
        def __getitem__(self, item):
            audit["target_reads"].append([engine.env.now, item.start])
            return super().__getitem__(item)

    def read(key, offset):
        audit["draft_reads"].append([engine.env.now, key, offset])
        return drafts(key, offset)

    def decide(view):
        audit["observations"].append([view.now_us, view.prefix, list(view.active),
                                      len(engine.events)])
        return policy(view)

    def cost(work):
        audit["charged"].append(work.id)
        return d if work.stage == "D" else v

    drafts = DraftTable(table)
    engine = Engine("probe", plan, cost, GreedyVerifier(Target(target), 2, bonus=False), [],
                    policy=decide, draft_provider=read, limit=2,
                    audit=True, reverse=reverse, by_parent=True)
    execute = engine.execute

    def register(key, duration):
        audit["registered"].append(key)
        return execute(key, duration)

    engine.execute = register
    return engine, audit


def stop_trial(gamma, d, v, reverse):
    window = WindowPolicy(gamma)

    def decide(view):
        return Stop("client_cancel") if view.settled else window(view)

    return instrument(decide, "ab", {"": "a", "a": "b"}, d, v, reverse)


def queue_trial(kind, reverse):

    def decide(view):
        common = dict(batch=f"r{view.round_id}", members=(view.request_id,),
                      deps=tuple(k for k, _ in view.settled), round_id=view.round_id)

        def draft(key, parent):
            return Work(key, "D", resource="draft", parent=parent, **common)

        def verify(key):
            return Work(key, "V", resource="verify", verify_paths=view.candidates[:1], **common)

        if not view.settled:
            jobs = [draft("D1", "a")]
            if kind != "absent":
                jobs.append(draft("D2", "b"))
            return (*jobs, verify("V1"))
        if view.active:
            return ()
        if not view.remaining:
            return Stop("limit")
        return verify("V2") if view.candidates else draft("fresh", view.prefix)

    # The live control changes only the target, preserving the input of D2.
    target = "bd" if kind == "live" else "zx"
    return instrument(decide, target, {"a": "c", "b": "d", "z": "x"},
                      3, 3, reverse, initial=("a", "b"))


def residual(engine):
    state = engine.requests["R"]
    return {name: sorted(items) for name, items in {
        "joins": engine.joins, "snapshots": engine.snapshots, "queries": engine.queries,
        "occupied": engine.occupied, "waiting": engine.waiting, "ready": engine.ready,
        "finished": engine.finished, "pending": state.pending, "drafts": state.drafts,
    }.items() if items}


def engine_record(engine, audit):
    # Only the evidence recorder catches baseline failures. Tests call run directly.
    error = None
    try:
        engine.run()
    except RuntimeError as exc:
        error = repr(exc)
    events = engine.events
    totals = summarize(events)
    trace = [[e["seq"], e["t_us"], e["event"], e["work_id"],
              e.get("path", e.get("prefix")), e.get("reason")] for e in events
             if e["event"] in ("start", "release", "pending", "retire", "cancel", "discard",
                               "invalidate_work", "verdict", "commit", "stop")]
    costs = {k: totals[k] for k in ("draft_busy_us", "verify_busy_us", "overlap_us",
                                    "invalid_draft_us", "drain_us", "last_commit_us")}
    return dict(error=error, final=engine.requests["R"].prefix, residual=residual(engine),
                trace=trace, **audit, **costs)


def zero_input(path, empty=False):
    data = json.loads(Path("experiments/E003/cases.json").read_text())
    data["async"]["targets"] = {}
    data["cases"] = [] if empty else [c for c in data["cases"] if c["id"] == "zero"]
    path.write_text(encode(data))
    return path


def records():
    for gamma, (d, v), reverse in product((1, 2), ((3, 1), (1, 3)), (False, True)):
        yield dict(case="stop", gamma=gamma, d=d, v=v, reverse=reverse,
                   **engine_record(*stop_trial(gamma, d, v, reverse)))
    for kind, reverse in product(("absent", "retired", "live"), (False, True)):
        yield dict(case="queue", kind=kind, reverse=reverse,
                   **engine_record(*queue_trial(kind, reverse)))
    for d, target in product((2000, 3000, 5000), ("ab", "a")):
        events = micro(target=target, old_us=d)
        rows, total = summarize_windows(events)
        v2 = next(e for e in events if e["event"] == "start" and e["work_id"] == "r2.V")
        yield dict(case="reuse", d=d, target=target, v2_us=v2["t_us"], bindings=v2["bindings"],
                   stop=total["stop_reason"], output=total["output"], reused=total["reused"],
                   wait_us=[r["reuse_wait_us"] for r in rows], drain_us=total["drain_us"])
    for empty in (False, True):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            config, out = zero_input(root / "in.json", empty), root / "out"
            record = dict(case="export", empty=empty)
            try:
                with redirect_stdout(io.StringIO()):
                    run(config, out)
            except ValueError as exc:
                record["error"] = repr(exc)
            else:
                manifest = json.loads((out / "manifest.json").read_text())
                record.update({k: manifest[k] for k in ("runs", "events", "windows", "sha256")})
                with (out / "requests.csv").open() as source:
                    record["requests"] = [[r["case_id"], r["output"], r["stop_reason"]]
                                          for r in csv.DictReader(source)]
            yield record


if __name__ == "__main__":
    for record in records():
        print(encode(record))
