"""Offline input oracle. No production replay, policy, verification or timing code."""

from collections import defaultdict
from functools import partial
from itertools import pairwise

from experiments.E008.events import verify_events
from experiments.E008.causality import validate
from experiments.E006.ledger import expected_ledger, expect
from experiments.E006.reference import check_stream, same
from experiments.E007.check import alternatives
from experiments.E007.analysis_reference import quotes

LATENCIES = "wait_us ttft_decode_us e2e_us service_us tpot_decode_us".split()


def distribution(total, key, values):
    ordered = sorted(v for v in values if v is not None)
    n = len(ordered)
    total[key + "_n"] = n
    total[key + "_mean"] = None if not n else sum(ordered) / n
    for pct in (50, 95):
        index = (pct * n + 99) // 100
        total[key + f"_p{pct}"] = ordered[index - 1] if n else None


def timing(rows, key, ref):
    """Use request lifetimes and work endpoints, independently of queue event deltas."""
    (total,) = rows["summary"]
    req = rows["requests"]
    commits = defaultdict(list)
    tokens = rows["tokens"] = []
    for at, r, _, chars in ref["records"].get("commit", []):
        prior = commits[r]
        pause = at - prior[-1] if prior else None
        ordinal = len(set(prior)) + 1
        for i, token in enumerate(chars):
            tokens.append(
                dict(
                    case_id=key,
                    request_id=r,
                    position=len(prior),
                    token=token,
                    t_us=at,
                    gap_us=0 if i else pause,
                    commit_index=ordinal,
                    commit_gap_us=None if i else pause,
                )
            )
            prior.append(at)

    for rank, r in enumerate(req):
        a, j, c = r["arrival_us"], r["admit_us"], r["stop_us"]
        times = commits[r["request_id"]]
        ok = r["stop_reason"] in {"eos", "limit"}
        r.update(
            rank=rank,
            completed=ok,
            censored_wait_us=c - a if r["limit"] and j is None else None,
            ttft_censored=bool(times) and not ok,
            ttft_decode_us=times[0] - a if times else None,
            e2e_us=c - a if ok else None,
            service_us=c - j if j is not None and ok else None,
            tpot_decode_us=sum(y - x for x, y in pairwise(times)) / (len(times) - 1)
            if ok and len(times) > 1
            else None,
        )
    regular = [q for q in req if q["limit"]]
    duration = ref["drain_us"]
    points = {0, duration, *(q["arrival_us"] for q in req)}
    jobs = []
    for wid, (_, stage, begin, end, _) in zip(ref["work_ids"], ref["works"], strict=True):
        points.update((begin, end))
        jobs.append((begin, end, stage, wid))
    intervals = rows["intervals"] = []
    for t, u in pairwise(sorted(points)):
        active = [q for q in regular if q["arrival_us"] <= t < q["stop_us"]]
        waiting = sum(q["admit_us"] is None or q["admit_us"] > t for q in active)
        running = [(kind, wid) for begin, end, kind, wid in jobs if begin <= t < end]
        stage, job = running[0] if running else (None, None)
        intervals.append(
            dict(
                case_id=key,
                start_us=t,
                end_us=u,
                queued=waiting,
                system=len(active),
                resident=len(active) - waiting,
                work_id=job,
                stage=stage,
            )
        )
    span = 0
    if not ref["covered"]:
        span = None
    elif regular:
        span = max(q["stop_us"] for q in regular) - min(q["arrival_us"] for q in regular)
    total.update(
        status="gap" if span is None else "complete" if span else "zero",
        active_span_us=span,
        idle_us=duration - sum(b - a for a, b, _, _ in jobs),
        peak_queue=max([0] + [i["queued"] for i in intervals]),
        queue_area_us=sum(
            (q["admit_us"] if q["admit_us"] is not None else duration) - q["arrival_us"] for q in regular
        ),
        system_area_us=sum(q["stop_us"] - q["arrival_us"] for q in regular),
        tokens_per_s=len(tokens) * 1e6 / span if span else None,
        window_tokens_per_s=len(tokens) * 1e6 / duration if span else None,
    )
    for k in LATENCIES:
        distribution(total, k, [r[k] for r in regular])
    for k in ("gap_us", "commit_gap_us"):
        distribution(total, k, [r[k] for r in tokens])
    total["mean_completion_us"] = total["e2e_us_mean"] if ref["covered"] else None


def chronology(key, case, ref, rows, stream, policy):
    """Cross-check timestamps, IDs, same-tick barriers and the entire external schedule."""
    settings = stream[0]
    expect(settings, protocol="online-1", t_us=0, resources=dict(D="draft", V="verify", X="link", Y="link"))
    if "order" in settings:
        raise ValueError("scenario contains private order")
    by_name = defaultdict(list)
    jobs = dict(zip(ref["work_ids"], ref["works"], strict=True))
    steps = {r["step"]: r for r in rows["steps"]}
    rank = {r: i for i, r in enumerate(ref["requests"])}
    starts, stops, freed, entered, created = {}, {}, {}, {}, {}
    external = defaultdict(list)
    phase = last = 0
    ar = policy == "ar_single"
    for seq, e in enumerate(stream, 1):
        k, t, r = e["event"], e["t_us"], e["request_id"]
        if type(t) is not int or t < last:
            raise ValueError(f"seq {seq} t_us")
        last = t
        phase += k == "step"
        expect(e, seq=seq, step=phase, case_id=key)
        by_name[k].append(e)
        if k == "arrival":
            expect(e, rank=rank[r], t_us=ref["requests"][r]["arrival_us"])
            entered[r] = seq
            external[t].append(seq)
        if k == "enqueue":
            expect(e, t_us=ref["requests"][r]["arrival_us"])
            if seq <= entered[r]:
                raise ValueError(f"premature enqueue {r!r}")
            external[t].append(seq)
        if k == "admit":
            if seq <= entered[r]:
                raise ValueError(f"premature admit {r!r}")
            expect(e, batch="A")
        if k == "step":
            s = steps[phase]
            expect(
                e,
                t_us=s["start_us"],
                target="A",
                draft=None,
                slots=s["slots"],
                waiting=s["waiting"],
                balance=s["balance"],
                prepared=False,
                fallback=False,
            )
            starts[phase] = seq
        if k == "stop":
            stops[r] = seq
            if not ref["requests"][r]["limit"]:
                external[t].append(seq)
        if k == "recycle":
            expect(e, batch="A", slot=ref["requests"][r]["slot"], t_us=ref["requests"][r]["stop_us"])
            if seq <= stops[r]:
                raise ValueError(f"premature recycle {r!r}")
            freed[r] = seq
        if e["work_id"] is not None:
            i, kind, a, b, group = jobs[e["work_id"]]
            expect(e, step=i, stage=kind, members=group, resource=settings["resources"][kind], batch_id="A")
            if k in ("create", "ready", "start"):
                expect(e, t_us=a)
                if k == "create":
                    created[i, kind] = seq
            if k in ("complete", "release"):
                expect(e, t_us=b)
        if k == "sync":
            s = steps[phase]
            expect(
                e,
                verification=s["verification"],
                v_done_us=s["v_done_us"],
                y_done_us=s["y_done_us"],
                target="A",
                d_ready_us=None,
            )
        if k == "select":
            if policy in ("trim", "efficiency"):
                expect(e, analysis=ref["records"]["analysis"][phase - 1])
            elif "analysis" in e:
                raise ValueError(f"step {phase} unexpected analysis")
        elif "analysis" in e:
            raise ValueError(f"seq {seq} extra analysis")
    same(
        [e["request_id"] for e in by_name["enqueue"]],
        [r for r, q in ref["requests"].items() if q["limit"]],
        "enqueue",
    )
    same(
        sorted(e["request_id"] for e in by_name["recycle"]),
        sorted(r for r, q in ref["requests"].items() if q["slot"] is not None),
        "recycle",
    )
    for e in by_name["arrival"]:
        t = e["t_us"]
        for done in by_name["release"] + by_name["sync"] + by_name["commit"]:
            if done["t_us"] == t and done["seq"] > e["seq"]:
                raise ValueError(f"seq {e['seq']} premature arrival")
    for e in by_name["admit"] + by_name["step"]:
        t = e["t_us"]
        prior = external[t] + [s["seq"] for s in by_name["recycle"] if s["t_us"] == t]
        if prior and max(prior) >= e["seq"]:
            raise ValueError(f"step {e['step']} premature refill")
    for i, s in steps.items():
        if starts[i] >= created[i, "V" if ar else "D"]:
            raise ValueError(f"step {i} premature work")
        actions = {
            k: [e["seq"] for e in by_name[k] if e["step"] == i]
            for k in (
                "release",
                "prepared",
                "select",
                "sent",
                "returned",
                "sync",
                "commit",
                "verdict",
                "target_read",
            )
        }
        if s["sync_us"] is not None:
            chain = [] if ar else [*actions["prepared"], *actions["select"], *actions["sent"]]
            chain.extend(
                [
                    created[i, "V"],
                    min(actions["target_read"]),
                    max(actions["verdict"]),
                    *actions["returned"],
                    *actions["sync"],
                    *actions["commit"],
                ]
            )
            if chain != sorted(chain) or max(actions["release"]) > actions["sync"][0]:
                raise ValueError(f"step {i} settlement order")
    same(len(starts), len(steps), "step count")
    same(len(by_name["returned"]), 0 if ar else len(ref["shapes"]), "return count")
    same(stream[-1]["event"], "end", "last event")


def inspect(key, case, model, policy, budget, stream, *, admission=None):
    ordered = sorted(case["requests"], key=lambda s: s["arrival_us"])
    case = dict(case, requests=ordered)
    rate = {k: v for k, v in model.items() if k != "id"}
    rule = partial(alternatives, policy) if policy in ("trim", "efficiency") else None
    validate(stream, policy == "ar_single")
    selection = rule or getattr(admission, 'forest_rule', None)
    ref = check_stream(case, policy, budget, rate, stream, prefix_rule=selection, online=True,
                       admission=admission)
    if admission is not None:
        # Online-2 validates the new header and decisions separately. Keep the
        # original seq through all legacy causal and business field checks.
        head = dict(stream[0], protocol="online-1")
        del head["admission"]
        stream = [head, *stream[1:]]
    rows = expected_ledger(key, ref, rate, case, policy, budget, stream)
    chronology(key, case, ref, rows, stream, policy)
    business = stream if admission is None else [e for e in stream if e["event"] != "decision"]
    verify_events(ref, rows, business, policy)
    rows["quotes"] = []
    if rule:
        for values in quotes(key, ref, budget):
            rows["quotes"].append(
                dict(
                    zip(
                        (
                            "case_id step select_us n B clipped k L P H idle numerator "
                            "V_us fallback penalty_us step_us chosen work_id"
                        ).split(),
                        values,
                        strict=True,
                    )
                )
            )
    timing(rows, key, ref)
    registrations = [
        dict(case_id=key, seq=i, t_us=w[2], stage=w[1], work_id=wid)
        for i, (wid, w) in enumerate(zip(ref["work_ids"], ref["works"], strict=True), 1)
    ]
    reached = len(ref["requests"])
    arrival = dict(
        case_id=key,
        planned=len(ordered),
        arrived=reached,
        unarrived=len(ordered) - reached,
        notices=[[s["id"], s["arrival_us"]] for s in ordered[:reached]],
        unarrived_ids=[s["id"] for s in ordered[reached:]],
    )
    return rows, registrations, arrival
