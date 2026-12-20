"""Paired scoring of frozen E009 tokens and online-3 legacy-rule compatibility."""

from collections import Counter
import gzip
from itertools import groupby
import json
from pathlib import Path
import sys

from specsim.admission_plan import parse_plan, plans
from specsim.online import simulate
from specsim.service import observe, BUDGET


def dumps(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def run(out):
    total = Counter()
    with out.open("xb") as f, gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as archive:
        for group in ("c1", "c2", "c3", "c4", "c5"):
            config = Path("experiments/E009", group + ".json")
            data = Path("results/E009", group)
            with (
                gzip.open(data / "events.jsonl.gz", "rt") as events,
                gzip.open(data / "registrations.jsonl.gz", "rt") as jobs,
            ):
                by_trial = lambda file: groupby(map(json.loads, file), lambda e: e["case_id"])
                for (tag, plan), (key, stream), (who, calls) in zip(
                    plans(parse_plan(config.read_bytes())), by_trial(events), by_trial(jobs), strict=True
                ):
                    assert key == who == tag["case_id"]
                    log, registered = list(stream), []
                    scores = {}
                    for name, first, period in (("wide", 10**6, 10**6), ("tight", 10, 5)):
                        budgets = {
                            r["id"]: dict(first_budget_us=first, period_us=period) for r in plan["requests"]
                        }
                        scores[name] = observe(log, budgets)
                        total[name] += scores[name]["slo"][0]["passed"]
                    actual = simulate(**plan, deadlines=budgets, registrations=registered)
                    assert observe(actual) == scores["tight"]
                    assert actual[0]["protocol"] == "online-3"
                    actual[0]["protocol"] = "online-2"
                    for event in actual:
                        if event["event"] == "arrival":
                            for k in BUDGET:
                                assert event.pop(k) == budgets[event["request_id"]][k]
                    assert dumps(actual) == dumps(log), key
                    assert dumps(list(calls)) == dumps(
                        [dict(case_id=key, seq=i, **c) for i, c in enumerate(registered, 1)]
                    ), key
                    total.update(
                        trials=1, requests=len(plan["requests"]), events=len(log), jobs=len(registered)
                    )
                    archive.write((dumps(dict(group=group, case_id=key, **scores)) + "\n").encode())
    assert total["trials"] == 2951 and total["wide"] == total["requests"] > total["tight"]
    print(dumps(total))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
