"""Observable decode timing. Integrate sustained counts between consecutive event times."""

from itertools import groupby
from .batch_stats import check

LATENCIES = ("wait_us", "ttft_decode_us", "e2e_us", "service_us", "tpot_decode_us")
REQUEST_EXTRA = ("rank", "completed", "censored_wait_us", "ttft_censored", *LATENCIES[1:])
TOKEN = "case_id request_id position token t_us gap_us commit_index commit_gap_us".split()
INTERVAL = "case_id start_us end_us queued system resident work_id stage".split()


def stats(name, xs):
    values = sorted(x for x in xs if x is not None)
    n = len(values)
    return {
        name + "_n": n,
        name + "_mean": sum(values) / n if n else None,
        name + "_p50": values[(n - 1) // 2] if n else None,
        name + "_p95": values[(95 * n - 1) // 100] if n else None,
    }


def measure(events):
    key, end = events[0]["case_id"], events[-1]["t_us"]
    rows, intervals, tokens = {}, [], []
    queued = system = prior = 0
    job = stage = None
    for t, batch in groupby(events, key=lambda e: e["t_us"]):
        if t > prior:
            intervals.append(
                dict(
                    case_id=key,
                    start_us=prior,
                    end_us=t,
                    queued=queued,
                    system=system,
                    resident=system - queued,
                    work_id=job,
                    stage=stage,
                )
            )
        prior = t
        for e in batch:
            rid, kind = e["request_id"], e["event"]
            if kind == "arrival":
                rows[rid] = dict(
                    arrival_us=t,
                    rank=e["rank"],
                    limit=e["limit"],
                    admit_us=None,
                    first_commit_us=None,
                    last_commit_us=None,
                    count=0,
                    commits=0,
                )
                system += int(e["limit"] > 0)
            elif kind == "enqueue":
                queued += 1
            elif kind == "admit":
                queued -= 1
                rows[rid]["admit_us"] = t
            elif kind == "start":
                check(job is None, "concurrent online devices")
                job, stage = e["work_id"], e["stage"]
            elif kind == "release":
                check(job == e["work_id"], "unexpected release")
                job = stage = None
            elif kind == "commit":
                row = rows[rid]
                row["commits"] += 1
                if row["first_commit_us"] is None:
                    row["first_commit_us"] = t
                for i, token in enumerate(e["tokens"]):
                    last = row["last_commit_us"]
                    gap = t - last if last is not None else None
                    tokens.append(
                        dict(
                            case_id=key,
                            request_id=rid,
                            position=row["count"],
                            token=token,
                            t_us=t,
                            gap_us=gap,
                            commit_index=row["commits"],
                            commit_gap_us=None if i else gap,
                        )
                    )
                    row["last_commit_us"] = t
                    row["count"] += 1
            elif kind == "stop":
                r = rows[rid]
                a, j, f, n = r["arrival_us"], r["admit_us"], r["first_commit_us"], r["count"]
                ok = e["reason"] in ("limit", "eos")
                if r["limit"]:
                    system -= 1
                    queued -= int(j is None)
                r.update(
                    completed=ok,
                    stop_us=t,
                    wait_us=None if j is None else j - a,
                    censored_wait_us=t - a if j is None and r["limit"] else None,
                    ttft_censored=not ok and f is not None,
                    ttft_decode_us=f - a if f is not None else None,
                    e2e_us=t - a if ok else None,
                    service_us=t - j if ok and j is not None else None,
                    tpot_decode_us=(r["last_commit_us"] - f) / (n - 1) if ok and n >= 2 else None,
                )
        check(0 <= queued <= system, "queue occupancy")
    check(job is None and not system and not queued, "unfinished flow")
    covered = events[-1]["covered"]
    positive = [r for r in rows.values() if r["limit"]]
    span = None
    if covered:
        span = max(r["stop_us"] for r in positive) - min(r["arrival_us"] for r in positive) if positive else 0

    def area(weight):
        return sum((v["end_us"] - v["start_us"]) * weight(v) for v in intervals)

    queue, total = area(lambda v: v["queued"]), area(lambda v: v["system"])
    check(
        queue == sum(r["wait_us"] if r["wait_us"] is not None else r["censored_wait_us"] for r in positive),
        "queue integral",
    )
    check(total == sum(r["stop_us"] - r["arrival_us"] for r in positive), "system integral")
    check(
        total == queue + sum(e["duration_us"] * len(e["members"]) for e in events if e["event"] == "start"),
        "resident work integral",
    )
    result = dict(
        covered=covered,
        drain_us=end,
        output_tokens=len(tokens),
        status="gap" if not covered else "complete" if span else "zero",
        active_span_us=span,
        idle_us=area(lambda v: v["work_id"] is None),
        peak_queue=max((v["queued"] for v in intervals), default=0),
        queue_area_us=queue,
        system_area_us=total,
        tokens_per_s=1e6 * len(tokens) / span if span else None,
        window_tokens_per_s=1e6 * len(tokens) / end if span else None,
    )
    for k in LATENCIES:
        result.update(stats(k, (r[k] for r in positive)))
    for k in ("gap_us", "commit_gap_us"):
        result.update(stats(k, (r[k] for r in tokens)))
    return dict(requests=rows, tokens=tokens, intervals=intervals, summary=result)
