"""Configuration-side oracle. All expectations originate from the offline reference."""

from collections import defaultdict
from experiments.E006.ledger import encoded
from experiments.E009.reference import Boundaries, derive


class Timed(Boundaries):
    def __init__(self, tag, case, model):
        super().__init__(case, model, tag["policy"], tag["rule"], tag["cap"])
        ordered = sorted(case["requests"], key=lambda x: x["arrival_us"])
        self.order = [s["id"] for s in ordered]
        self.starts = {s["id"]: s["arrival_us"] for s in ordered}
        self.terms = case["objectives"][tag["objective"]]

    def __call__(self, number, now, old, fifo, *, committed):
        if self.rule not in ("first_only", "deadline"):
            return super().__call__(number, now, old, fifo)
        cohort = [r for r in old if r is not None]
        waiting = fifo[: old.count(None)]
        low = 0 if cohort else 1
        costs = [self.price(i) for i in range(len(old) + 1)]
        quotes = []
        for n in range(low, len(waiting) + 1):
            left, right = costs[len(cohort) + n], costs[len(waiting) - n]
            c = now + left["G"]
            h = c + right["G"]
            victims, people = [], []
            for rid in cohort + waiting:
                k = committed.get(rid, 0)
                b = self.terms[rid]
                due = self.starts[rid] + b["first_budget_us"] + k * b["period_us"]
                delivery = c if rid in cohort + waiting[:n] else h
                included = k == 0 or self.rule != "first_only"
                overdue = max(delivery - due, 0)
                if included and delivery > due:
                    victims.append(delivery - due)
                people.append(
                    dict(
                        rank=self.order.index(rid),
                        j=k + 1,
                        scored=included,
                        deadline_us=due,
                        late_us=overdue,
                        predicted_us=delivery,
                    )
                )
            quotes.append(
                dict(
                    current=left,
                    later=right,
                    C=c,
                    H=h,
                    J=h - now,
                    a=n,
                    eligible=True,
                    people=people,
                    score=[len(victims), sum(victims), h - now, -n],
                )
            )
        # Independently eliminate all non-minimizers one component at a time.
        tied = quotes
        for j in range(4):
            minimum = min(x["score"][j] for x in tied)
            tied = [x for x in tied if x["score"][j] == minimum]
        (winner,) = tied
        a = winner["a"]
        prior = [self.history[r] for r in waiting]
        self.history.update(waiting[a:])
        self.records.append(
            dict(
                decision_id=number,
                next_step=number,
                step=number - 1,
                t_us=now,
                rule=self.rule,
                cap=None,
                slots_before=old,
                queue=fifo,
                r=len(cohort),
                q=len(fifo),
                u=len(waiting),
                lower=low,
                a=a,
                admitted=waiting[:a],
                deferred=waiting[a:],
                prior=prior,
                counts=[self.history[r] for r in waiting],
                offers=quotes,
            )
        )
        return a


def expected(tag, case, model, log):
    oracle = Timed(tag, case, model)
    key = tag["case_id"]
    if log[0].get("protocol") != "online-3":
        raise ValueError(f"{key} seq 1 protocol")
    clean = [dict(log[0], protocol="online-2")]
    for e in log[1:]:
        if e["event"] == "arrival":
            e = e.copy()
            rid = e["request_id"]
            for field in ("first_budget_us", "period_us"):
                if rid not in oracle.terms or encoded(e.pop(field, None)) != encoded(
                    oracle.terms[rid][field]
                ):
                    raise ValueError(f"{key} seq {e['seq']} request {rid} {field}")
        clean.append(e)
    rows, jobs, notices = derive(tag, case, model, clean, oracle=oracle)
    timing(key, oracle, rows)
    return rows, jobs, notices


def timing(key, oracle, rows):
    stamps = defaultdict(list)
    for token in rows["tokens"]:
        stamps[token["request_id"]].append(token["t_us"])
    records, tokens, forecasts = [], [], []
    (total,) = rows["summary"]
    for user in rows["requests"]:
        rid = user["request_id"]
        values = stamps[rid]
        terms = oracle.terms[rid]
        f, p = terms["first_budget_us"], terms["period_us"]
        s = oracle.starts[rid]
        due = s + f
        delays = {}
        for j, t in enumerate(values, 1):
            behind = max(t - due, 0)
            if behind:
                delays[j] = behind
            tokens.append(
                dict(case_id=key, request_id=rid, j=j, delivered_us=t, deadline_us=due, late_us=behind)
            )
            due += p
        complete = user["completed"]
        state = (
            "zero"
            if not user["limit"]
            else "complete"
            if complete
            else "censored_miss"
            if delays
            else "unknown"
        )
        first = None if not values else values[0] <= s + f
        period = joint = passed = None
        if len(values) > 1 and complete:
            period = values[-1] <= values[0] + (len(values) - 1) * p
        if state == "complete":
            joint = first and (len(values) == 1 or period)
            passed = len(delays) == 0
        elif delays:
            passed = False
        records.append(
            dict(
                case_id=key,
                request_id=rid,
                arrival_us=s,
                **terms,
                state=state,
                count=len(values),
                ttft_us=user["ttft_decode_us"],
                tpot_us=user["tpot_decode_us"],
                first_ok=first,
                tpot_ok=period,
                joint_ok=joint,
                prefix_ok=passed,
                first_late_j=min(delays, default=None),
                late_count=len(delays),
                max_late_us=max(delays.values(), default=0),
                overdue_pending=not complete and total["drain_us"] > due,
            )
        )
    states = [r["state"] for r in records if r["state"] != "zero"]
    valid = total["status"] != "gap"
    n = len(states)
    passed = sum(r["prefix_ok"] is True for r in records) if valid else None
    summary = dict(
        case_id=key,
        eligible=n,
        completed=states.count("complete"),
        censored_miss=states.count("censored_miss"),
        unknown=states.count("unknown"),
        passed=passed,
        prefix_rate=passed / n if n and valid else None,
    )
    for item in ("first", "tpot", "joint"):
        outcomes = [r[item + "_ok"] for r in records]
        n = len(records) - outcomes.count(None)
        summary[item + "_n"] = n
        summary[item + "_passed"] = outcomes.count(True) if valid else None
        summary[item + "_rate"] = outcomes.count(True) / n if n and valid else None
    for d in oracle.records:
        for quote in d["offers"]:
            chosen = d["a"] == quote["a"]
            for p in quote.get("people", ()):
                rid = oracle.order[p["rank"]]
                item = dict(
                    case_id=key,
                    request_id=rid,
                    decision_id=d["decision_id"],
                    t_us=d["t_us"],
                    a=quote["a"],
                    chosen=chosen,
                    C=quote["C"],
                    H=quote["H"],
                    score=quote["score"],
                    actual_us=None,
                    error_us=None,
                    outcome=None,
                    **p,
                )
                if chosen:
                    item["outcome"] = "censored"
                    if len(stamps[rid]) >= p["j"]:
                        got = stamps[rid][p["j"] - 1]
                        status = [["on_time", "false_on_time"], ["false_late", "late"]]
                        item.update(
                            actual_us=got,
                            error_us=got - p["predicted_us"],
                            outcome=status[p["predicted_us"] > p["deadline_us"]][got > p["deadline_us"]],
                        )
                forecasts.append(item)
    rows.update(slo=[summary], slo_requests=records, slo_tokens=tokens, forecasts=forecasts)
