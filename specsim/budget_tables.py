"""Project audited single-batch and AR records. No simulation or private inputs."""
import json
from itertools import groupby

from .batch_stats import REQUEST_FIELDS, STEP_FIELDS, WORK_FIELDS, check, encode, replay
from .publication import write_csv

COUNTS = ("candidates", "selected", "score", "idle", "accepted", "bonus", "correction",
          "ar", "output_tokens")
IDENTITY = ("case_id", "step", "request_id", "round_id", "producer", "root")
FIELDS = {
    "works": WORK_FIELDS,
    "steps": STEP_FIELDS + ("policy", "batch_budget", "select_us") + COUNTS,
    "requests": REQUEST_FIELDS,
    "allocations": IDENTITY + ("policy", "batch_budget", "cap", "goal", "phase_cap",
                               "candidates", "selected", "rows", "score", "phase_left",
                               "final_left", "accepted", "matched", "reason", "extra", "delta",
                               "verification", "sync_us"),
    "candidates": IDENTITY + ("node_id", "path", "parent_id", "token", "score", "selected",
                              "pick_order", "phase", "accepted", "retirement", "retired_us"),
}


def project(stream, *, audit=None):
    works, steps, requests, total = (audit or replay)(stream)
    settings = stream[0]
    check("batch_budget" in settings or settings["mode"] in ("ar", "ar_single"),
          "six tables require batch_budget and policy for single; use batch_stats.replay for static work")
    policy = settings.get("policy", settings["mode"])
    candidates, allocations = [], []
    grouped = {step: list(rows) for step, rows in groupby(stream, lambda e: e["step"])}
    for step in steps:
        number = step["step"]
        rows = grouped[number]
        case = dict(case_id=total["case_id"], step=number)
        decision = next((e for e in rows if e["event"] == "select"), None)
        verdicts = {e["request_id"]: e for e in rows if e["event"] == "verdict"}
        retirements = {(e["request_id"], e["node_id"]): e for e in rows if e["event"] == "retire"}
        accepted = {(e["request_id"], e["node_id"]) for e in rows if e["event"] == "accept"}
        deltas = json.loads(step["increments"]) if step["increments"] else {}
        picks = {}
        if decision:
            for i, pick in enumerate(decision["picks"], 1):
                picks[pick["request_id"], pick["node_id"]] = (i, pick["phase"])
            for row in decision["allocations"]:
                rid = row["request_id"]
                v = verdicts[rid]
                allocation = dict(row, **case, policy=policy, batch_budget=decision["batch_budget"],
                                  candidates=encode(row["candidates"]), selected=encode(row["selected"]),
                                  matched=encode(v["matched"]), accepted=len(v["matched"]),
                                  reason=v["reason"], extra=v["extra"], delta=deltas[rid],
                                  verification=step["verification"], sync_us=step["sync_us"])
                allocations.append(allocation)
        for e in rows:
            if e["event"] != "draft_read":
                continue
            for node in e["nodes"]:
                key = node["request_id"], node["node_id"]
                order, phase = picks.get(key, (None, None))
                end = retirements[key]
                candidates.append(dict(node, **case, root=e["snapshot"]["prefix"],
                                       selected=int(key in picks), pick_order=order, phase=phase,
                                       accepted=int(key in accepted), retirement=end["reason"],
                                       retired_us=end["t_us"]))
        step.update(policy=policy, batch_budget=settings.get("batch_budget"),
                    select_us=decision["t_us"] if decision else None,
                    candidates=len(retirements), selected=len(picks), accepted=len(accepted),
                    idle=decision["idle"] if decision else 0, score=decision["score"] if decision else 0,
                    output_tokens=sum(map(len, deltas.values())))
        for reason in ("bonus", "correction", "ar"):
            step[reason] = sum(v["reason"] == reason for v in verdicts.values())
        check(step["output_tokens"] == sum(step[k] for k in ("accepted", "bonus", "correction", "ar")),
              "unaccounted output token")
    total.update(policy=policy, batch_budget=settings.get("batch_budget"))
    for k in COUNTS:
        count = sum(step[k] for step in steps)
        check(k not in total or total[k] == count, "step total disagrees with request total")
        total[k] = count
    return dict(works=works, steps=steps, requests=requests, candidates=candidates,
                allocations=allocations, summary=[total])


def tables(events):
    """A physical run is contiguous. Reject duplicate IDs and partial histories."""
    result = {name: [] for name in (*FIELDS, "summary")}
    seen = set()
    for case, stream in groupby(events, lambda e: e["case_id"]):
        check(case not in seen, "duplicate trial")
        seen.add(case)
        for table, records in project(list(stream)).items():
            result[table].extend(records)
    check(seen, "empty input")
    return result


def export(directory, data):
    directory.mkdir(parents=True, exist_ok=False)
    for name, rows in data.items():
        columns = FIELDS[name] if name != "summary" else list(rows[0])
        write_csv(directory / f"{name}.csv", rows, columns)
