"""Replay online-2 without running admission rules or consulting an external plan."""

from collections import Counter
from .batch_stats import check, expect
from .flow_replay import OnlineAudit, tables
from .shape_replay import rebuild_execution


def root(costs, ar, size):
    if not size:
        return dict(L=0, P=0, fallback=False, penalty_us=0, V_us=0, G=0)
    v = rebuild_execution(costs["V"], [{"selected": []}]*size)
    total = v["duration_us"] + (0 if ar else sum(costs[s] for s in "DXY"))
    return dict(L=size, P=v["P"], fallback=v["fallback"], penalty_us=v["penalty_us"],
                V_us=v["duration_us"], G=total)


class AdmissionAudit(OnlineAudit):
    protocol = "online-2"
    rules = ("fill", "split", "split_guard")

    def __init__(self, events):
        super().__init__(events)
        identity = events[0]["admission"]
        check(isinstance(identity, dict) and set(identity) == {"rule", "cap"}, "seq 1 admission")
        self.rule, self.cap = identity["rule"], identity["cap"]
        if self.rule == "cap":
            check(type(self.cap) is int and 1 <= self.cap < events[0]["m"], "seq 1 invalid cap")
        else:
            check(self.rule in self.rules and self.cap is None, "seq 1 admission rule")
        self.history = Counter()
        self.raw = events

    def priority(self, now, head, quote):
        return (quote["J"], -quote["a"])

    def admission_count(self, now):
        step = self.number + 1
        old = self.slots["A"]
        r, q = len(self.group("A")), len(self.waiting)
        u = min(q, len(old)-r)
        head = list(self.waiting)[:u]
        prior = [self.history[rid] for rid in head]
        lower = int(not r)
        quotes = []
        if self.rule == "fill":
            a = u
        elif self.rule == "cap":
            check(r <= self.cap, f"decision {step} cap below occupancy")
            a = min(q, self.cap-r)
        else:
            if self.rule == "split_guard":
                for i, count in enumerate(prior, 1):
                    if count:
                        lower = i
            best = None
            for value in range(int(not r), u+1):
                first = root(self.costs, not self.dynamic, r+value)
                rest = root(self.costs, not self.dynamic, u-value)
                price = first["G"] + rest["G"]
                quotes.append(dict(a=value, current=first, later=rest, eligible=value >= lower, J=price))
                score = self.priority(now, head, quotes[-1])
                if value >= lower and (best is None or score < best):
                    a, best = value, score
        self.history.update(head[a:])
        record = self.take("decision", now, decision_id=step, next_step=step, request_id=None,
                           rule=self.rule, cap=self.cap, slots_before=old, queue=list(self.waiting),
                           r=r, q=q, u=u, lower=lower, a=a, admitted=head[:a], deferred=head[a:],
                           prior=prior, counts=[self.history[rid] for rid in head], offers=quotes)
        # The decision, FIFO admissions and slot freeze form one atomic dispatch.
        pos = record["seq"]
        following = self.raw[pos:pos+a+1]
        check([e["event"] for e in following] == ["admit"]*a + ["step"],
              f"seq {pos} decision {step} interrupted admission")
        return a


def replay(events):
    return tables(events, auditor=AdmissionAudit)
