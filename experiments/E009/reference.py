"""Independent online-2 input audit. Derive the entire schedule, then bind the observations."""

from collections import Counter
from itertools import pairwise
import re

from experiments.E006.ledger import encoded
from experiments.E006.reference import cost
from experiments.E008.reference import inspect


class Boundaries:
    def __init__(self, case, model, policy, rule, cap):
        self.rate = {k: v for k, v in model.items() if k != "id"}
        self.overhead = 0 if policy == "ar_single" else sum(case[k] for k in "dxy")
        self.rule, self.cap = rule, cap
        self.history = Counter()
        self.records = []

    def price(self, n):
        v = cost(self.rate, [1] * n) if n else None
        return dict(
            L=n,
            P=v["P"] if n else 0,
            fallback=bool(n and v["fallback"]),
            penalty_us=v["penalty_us"] if n else 0,
            V_us=v["duration_us"] if n else 0,
            G=self.overhead + v["duration_us"] if n else 0,
        )

    def __call__(self, number, now, old, fifo, *, committed=None):
        r = sum(rid is not None for rid in old)
        heads = fifo[: old.count(None)]
        u = len(heads)
        lower = 0 if r else 1
        prior = [self.history[rid] for rid in heads]
        alternatives = []
        if self.rule == "cap":
            if r > self.cap:
                raise ValueError(f"decision {number} cap")
            a = min(self.cap - r, len(fifo))
        elif self.rule == "fill":
            a = u
        else:
            if self.rule == "split_guard":
                protected = [i + 1 for i, rid in enumerate(heads) if self.history[rid]]
                lower = max([lower] + protected)
            for take in range(u, 0 if r == 0 else -1, -1):
                left = self.price(r + take)
                right = self.price(u - take)
                alternatives.append(
                    dict(
                        a=take, eligible=take >= lower, current=left, later=right, J=left["G"] + right["G"]
                    )
                )
            a = min((x for x in alternatives if x["eligible"]), key=lambda x: x["J"])["a"]
        for rid in heads[a:]:
            self.history[rid] += 1
        self.records.append(
            dict(
                decision_id=number,
                next_step=number,
                t_us=now,
                step=number - 1,
                rule=self.rule,
                cap=self.cap,
                slots_before=old,
                queue=fifo,
                r=r,
                q=len(fifo),
                u=u,
                lower=lower,
                a=a,
                admitted=heads[:a],
                deferred=heads[a:],
                prior=prior,
                counts=[self.history[rid] for rid in heads],
                offers=alternatives[::-1],
            )
        )
        return a


def decision_rows(key, records, rows, stream):
    ds, qs, waits = [], [], []
    n = 0
    for i, e in enumerate(stream):
        if e["event"] != "decision":
            continue
        where = f"seq {i + 1} decision {n + 1}"
        if n >= len(records):
            raise ValueError(f"{where} unexpected dispatch")
        d = records[n]
        n += 1
        expected = dict(
            d,
            event="decision",
            case_id=key,
            seq=i + 1,
            work_id=None,
            stage=None,
            resource=None,
            request_id=None,
            batch_id=None,
            branch_id=None,
            members=[],
            deps=[],
        )
        if encoded(e) != encoded(expected):
            fields = [
                k
                for k in e.keys() | expected.keys()
                if k not in e or k not in expected or encoded(e[k]) != encoded(expected[k])
            ]
            raise ValueError(f"{where} FIFO {d['queue']} invalid {sorted(fields)}")
        for offset, rid in enumerate(d["admitted"], 1):
            item = stream[i + offset]
            if item["event"] != "admit" or item["request_id"] != rid:
                raise ValueError(f"{where} interrupted FIFO at request {rid!r}")
        if stream[i + d["a"] + 1]["event"] != "step":
            raise ValueError(f"{where} not immediately followed by frozen step")
        step = rows["steps"][n - 1]
        sync = step["sync_us"]
        elapsed = (sync if sync is not None else rows["summary"][0]["drain_us"]) - d["t_us"]
        result = {k: v for k, v in d.items() if k not in ("offers", "step")}
        result.update(
            case_id=key,
            n=d["a"] + d["r"],
            k=step["selected"],
            L=step.get("L"),
            P=step.get("P"),
            sync_us=sync,
            observed_us=elapsed,
            quotes=len(d["offers"]),
            J=None,
            current_us=None,
            later_us=None,
            error_us=None,
            comparable=False,
        )
        for opt in d["offers"]:
            quote = dict(
                case_id=key,
                decision_id=n,
                a=opt["a"],
                eligible=opt["eligible"],
                J=opt["J"],
                chosen=opt["a"] == d["a"],
            )
            for group in ("current", "later"):
                quote.update({group + "_" + k: v for k, v in opt[group].items()})
            qs.append(quote)
            if quote["chosen"]:
                result.update(
                    current_us=quote["current_G"],
                    later_us=quote["later_G"],
                    J=opt["J"],
                    comparable=sync is not None,
                    error_us=elapsed - quote["current_G"] if sync is not None else None,
                )
        ds.append(result)
    if n != len(records):
        raise ValueError(f"missing decision {n + 1}")
    for request in rows["requests"]:
        rid = request["request_id"]
        eligible = [d for d in ds if rid in d["deferred"] + d["admitted"]]
        deferred = [d for d in eligible if rid not in d["admitted"]]
        duration = sum(d["observed_us"] for d in deferred)
        commits = [
            t["t_us"]
            for t in rows["tokens"]
            if t["request_id"] == rid and (not t["position"] or t["commit_gap_us"] is not None)
        ]
        observed = request["admit_us"] if request["admit_us"] is not None else request["stop_us"]
        ordinary = observed - request["arrival_us"] - duration if request["limit"] else None
        if (ordinary or 0) < 0 or (ds and ds[0]["rule"] == "split_guard" and len(deferred) > 1):
            raise ValueError(f"request {rid!r} illegal deferral")
        waits.append(
            dict(
                case_id=key,
                request_id=rid,
                first_eligible_us=eligible[0]["t_us"] if eligible else None,
                deferred_us=duration,
                deferred_count=len(deferred),
                ordinary_us=ordinary,
                max_commit_gap_us=max((b - a for a, b in pairwise(commits)), default=None),
                **{
                    k: request[k]
                    for k in (
                        "arrival_us",
                        "admit_us",
                        "stop_us",
                        "completed",
                        "censored_wait_us",
                        "first_commit_us",
                    )
                },
            )
        )
    rows.update(decisions=ds, admission_quotes=qs, admission_requests=waits)


def derive(tag, case, model, stream, *, oracle=None):
    key, policy = tag["case_id"], tag["policy"]
    identity = dict(rule=tag["rule"], cap=tag["cap"])
    if oracle is None:
        oracle = Boundaries(case, model, policy, **identity)
    if stream[0].get("protocol") != "online-2" or encoded(stream[0].get("admission")) != encoded(identity):
        raise ValueError(f"{key} seq 1 admission identity")
    try:
        rows, jobs, notices = inspect(key, case, model, policy, tag["B"], stream, admission=oracle)
        decision_rows(key, oracle.records, rows, stream)
    except (KeyError, ValueError, TypeError, AssertionError, IndexError, AttributeError) as exc:
        # A wrong admission can first surface as a mismatch of later work lengths.
        # Attribute that discrepancy to the first differing input-derived decision.
        observed = (e for e in stream if e["event"] == "decision")
        for d, found in zip(oracle.records, observed):
            errors = [k for k in d if k not in found or encoded(d[k]) != encoded(found[k])]
            if errors:
                raise ValueError(
                    f"{key} seq {found['seq']} step {d['step']} decision {d['decision_id']} "
                    f"admission {errors} expected a={d['a']} FIFO {d['queue']}"
                ) from exc
        reason = str(exc)
        match = re.search(r"seq[ =](\d+)", reason)
        pos = int(match[1]) - 1 if match else None
        if pos is None or not 0 <= pos < len(stream):
            kind = next(
                (
                    name
                    for name in ("admit", "sync", "start", "stop", "release", "decision")
                    if name in reason
                ),
                "step",
            )
            pos = next((i for i, e in enumerate(stream) if e["event"] == kind), 0)
        row = stream[pos]
        raise ValueError(
            f"{key} seq {pos + 1} step {row['step']} request {row['request_id']!r} "
            f"work {row['work_id']!r} {row['event']} {reason}"
        ) from exc
    return rows, jobs, notices
