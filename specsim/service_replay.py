"""Reconstruct timed choices from the observed, causally settled prefix only."""

from itertools import groupby
from .admission_replay import AdmissionAudit
from .admission_metrics import project, TABLES2
from .batch_stats import check
from .flow_replay import tables
from .service import BUDGET, SLO, FORECAST, validate, observe, forecasts

TABLES = {
    **TABLES2,
    **{name: header.split() for name, header in SLO.items()},
    "forecasts": FORECAST.split(),
}


class ServiceAudit(AdmissionAudit):
    rules = AdmissionAudit.rules + ("deadline", "first_only")

    def __init__(self, stream):
        check(stream[0]["protocol"] == "online-3", "seq 1 wrong protocol")
        old = [dict(stream[0], protocol="online-2")]
        self.terms = {}
        for event in stream[1:]:
            if event["event"] == "arrival":
                event = event.copy()
                rid = event["request_id"]
                try:
                    values = {k: event.pop(k) for k in BUDGET}
                    validate([rid], {rid: values})
                except (KeyError, ValueError) as exc:
                    raise ValueError(f"seq {event['seq']} request {rid!r} invalid terms {exc}") from exc
                self.terms[rid] = values
            old.append(event)
        super().__init__(old)

    def priority(self, now, head, quote):
        if self.rule in AdmissionAudit.rules:
            return super().priority(now, head, quote)
        c = now + quote["current"]["G"]
        h = now + quote["J"]
        people = []
        misses = total = 0
        old = self.group("A")
        take = quote["a"]
        for rid in list(old) + head:
            prior = len(self.requests[rid]["output"])
            terms = self.terms[rid]
            given = self.params[rid]
            due = given["t_us"] + terms["first_budget_us"] + prior * terms["period_us"]
            predicted = h if rid in head[take:] else c
            delay = max(0, predicted - due)
            active = self.rule == "deadline" or prior == 0
            if active and delay:
                total += delay
                misses += 1
            people.append(
                dict(
                    rank=given["rank"],
                    j=prior + 1,
                    deadline_us=due,
                    predicted_us=predicted,
                    late_us=delay,
                    scored=active,
                )
            )
        quote.update(C=c, H=h, people=people, score=[misses, total, h - now, -take])
        return tuple(quote["score"])


def replay(log):
    rows = project(log, audit=lambda rows: tables(rows, auditor=ServiceAudit))
    rows.update(observe(log))
    rows["forecasts"] = list(forecasts(log))
    return rows


def rebuild_rows(events):
    out = {}
    for key, block in groupby(events, lambda e: e["case_id"]):
        check(key not in out, f"duplicate trial {key}")
        out[key] = replay(list(block))
    check(out, "no trials")
    return out
