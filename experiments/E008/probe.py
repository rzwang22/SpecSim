"""Small, repeatable pre/post probes. Run in the corresponding source snapshot."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from experiments.E008.fixtures import a1, raw
from specsim import batches
from specsim.experiment_config import load_cases


def timeline(events):
    for e in events:
        if e["event"] in ("arrival", "admit", "start", "stop", "end", "gap", "commit"):
            yield {
                k: e[k]
                for k in ("event", "t_us", "request_id", "members", "stage", "tokens", "reason")
                if k in e
            }


def a():
    if not Path("specsim/e008.py").exists():
        try:
            load_cases(raw(a1()), shaped=True, extra_policies=("trim", "efficiency"))
        except ValueError as exc:
            yield dict(old_cli=str(exc))
        simulate = batches.simulate
    else:
        from specsim.online import simulate
    yield from timeline(simulate(a1()["requests"], m=2, mode="ar_single", v={"kind": "fixed", "us": 5}))


def b():
    from experiments.E008.fixtures import barrier, gaps, sd

    for case in (barrier(), gaps(True), gaps(False)):
        yield from timeline(sd(case))


def c():
    from experiments.E008.fixtures import inputs
    from specsim.e006 import trials
    from specsim.online import simulate
    from specsim.shape_tables import trial

    for case in inputs():
        if case["id"] not in ("n7t11", "n7t12"):
            continue
        for plan in trials([case]):
            if plan.get("selector") not in ("trim", "efficiency", None):
                continue
            events = simulate(**plan)
            row = dict(case_id=plan["case_id"], timeline=list(timeline(events)))
            if Path("specsim/flow_metrics.py").exists():
                from specsim.flow_metrics import measure

                row["summary"] = measure(events)["summary"]
            else:
                try:
                    trial(events)
                except ValueError as exc:
                    row["legacy"] = str(exc)
            yield row


if __name__ == "__main__":
    for item in globals()[sys.argv[1]]():
        print(json.dumps(item, sort_keys=True))
