"""Audit only what has been published. No dispatch, optimizer or original plan imports."""

from collections import Counter
from fractions import Fraction
from .service_replay import ServiceAudit, TABLES as PREVIOUS
from .admission_metrics import project
from .batch_stats import check, encode, expect
from .budget_replay import rebuild_selection
from .flow_replay import tables
from .shape_replay import rebuild_execution
from .service import observe, forecasts
from .cutoff import cutoff, CUT

RULES = ("root_only", "tree_rate", "tree_guard", "deadline_tree")
TABLES = dict(
    PREVIOUS,
    **CUT,
    frontier=(
        "case_id step producer policy t0 t_D C0 g H0 members "
        "k ids rows L physical_rows padding fallback penalty_us V_us C T M W N chosen"
    ).split(),
)


def reconstruct(policy, people, root, options, caps, budget, cost, begin, now):
    """Enumerate legal extensions in canonical order, without consulting logged picks."""
    users = [p["request_id"] for p in people]
    n = len(users)
    by_id = {p["request_id"]: p for p in people}

    def quote(rows):
        return rebuild_execution(cost["V"], [{"selected": [None] * (b - 1)} for b in rows])

    def finish(price):
        return now + cost["X"] + price["duration_us"] + cost["Y"]

    g = finish(quote([1])) - begin
    first = finish(quote([1] * n))
    horizon = first + g
    menu = sorted(
        (by_id[r]["rank"], len(path) - len(root[r]), path, r, q)
        for r in users
        for path, q in options[r].items()
    )
    best = {}
    # This is the exhaustive replay path for small published pools. Fail explicitly
    # on unbounded frontiers instead of silently approximating a decision.
    if len(menu) > 20 and policy != "root_only":
        raise ValueError("exhaustive replay supports at most 20 eligible nodes")
    pending = [(0, ())]
    while pending:
        start, group = pending.pop()
        loads = Counter(r for _, _, _, r, _ in group)
        rows = [1 + loads[r] for r in users]
        v = quote(rows)
        c = finish(v)
        check(c - begin >= g, "lower bound")
        ok = {p["request_id"] for p in people if p["h"] and c <= p["s"] + p["F"] + p["c"] * p["P"]}
        misses = sum(p["h"] for p in people) - len(ok)
        w = 0
        for _, depth, _, r, q in group:
            p = by_id[r]
            if r in ok and p["s"] + p["F"] + (p["c"] + depth) * p["P"] < horizon:
                w += q
        score = n * 1000 + sum(node[-1] for node in group)
        k = len(group)
        rank = (
            misses if policy != "tree_rate" else 0,
            -w if policy == "deadline_tree" else 0,
            Fraction(-score, c - begin),
            c - begin,
            k,
            group,
        )
        if k not in best or rank < best[k][0]:
            best[k] = (
                rank,
                dict(
                    k=k,
                    ids=[[r, path] for _, _, path, r, _ in group],
                    rows=rows,
                    L=v["L"],
                    physical_rows=v["P"],
                    padding=v["H"],
                    fallback=v["fallback"],
                    penalty_us=v["penalty_us"],
                    V_us=v["duration_us"],
                    C=c,
                    T=c - begin,
                    M=misses,
                    W=w,
                    N=score,
                ),
            )
        if k + n == budget or policy == "root_only":
            continue
        for i in range(start, len(menu)):
            _, d, path, r, _ = menu[i]
            if loads[r] + 1 < caps[r] and (
                d == 1 or any(a == r and t == path[:-1] for _, _, t, a, _ in group)
            ):
                pending.append((i + 1, group + (menu[i],)))
    winner = min(best, key=lambda k: best[k][0])
    return dict(
        t0=begin,
        t_D=now,
        C0=first,
        g=g,
        H0=horizon,
        members=people,
        choices=[best[k][1] for k in sorted(best)],
        chosen=winner,
    )


class ForestAudit(ServiceAudit):
    @staticmethod
    def supports_policy(name):
        return name in (*RULES, "trim", "efficiency")

    def __init__(self, stream):
        check(stream[0]["protocol"] == "online-4", "protocol")
        super().__init__([dict(stream[0], protocol="online-3"), *stream[1:]])
        self.missed = set()
        self.prepared_seq = {e["step"]: e["seq"] for e in stream if e["event"] == "prepared"}

    def commit(self, c, t, rid, *args):
        prior = len(self.requests[rid]["output"])
        delta = super().commit(c, t, rid, *args)
        term = self.terms[rid]
        if delta and t > self.params[rid]["t_us"] + term["first_budget_us"] + prior * term["period_us"]:
            self.missed.add(rid)
        return delta

    def select(self, now, source, group):
        if self.policy not in RULES:
            event, selected = super().select(now, source, group)
        else:
            event = self.take(
                "select", now, producer=source, policy=self.policy, batch_budget=self.budget
            )
            check(self.nodes.keys() == set(group), "incomplete candidate publication")
            people, roots, options, caps = [], {}, {}, {}
            for r, s in self.params.items():
                if r not in group:
                    continue
                terms = self.terms[r]
                roots[r] = self.requests[r]["output"]
                caps[r] = s["budget"]
                people.append(
                    dict(
                        request_id=r,
                        rank=s["rank"],
                        s=s["t_us"],
                        F=terms["first_budget_us"],
                        P=terms["period_us"],
                        c=len(roots[r]),
                        h=r not in self.missed,
                    )
                )
                options[r] = {
                    z["path"]: z["score"]
                    for z in self.nodes[r]
                    if z["score"] and len(z["path"]) < s["limit"] and "␃" not in z["path"]
                }
            proof = reconstruct(
                self.policy,
                people,
                roots,
                options,
                caps,
                self.budget,
                self.costs,
                self.steps[-1]["start_us"],
                now,
            )
            actual = [[p["request_id"], p["path"]] for p in event["picks"]]
            check(
                actual == proof["choices"][proof["chosen"]]["ids"]
                and all(p["phase"] == 2 for p in event["picks"]),
                "wrong selected subtree",
            )
            fields, selected = rebuild_selection(
                event["picks"],
                source,
                "custom",
                self.budget,
                self.nodes,
                self.params,
                self.requests,
                self.ordinal,
                self.costs,
            )
            expect(event, analysis=proof, **fields)
            self.nodes.clear()
        check(event["seq"] > self.prepared_seq[self.number], "selection before prepared")
        return event, selected


def replay(log):
    rows = project(log, audit=lambda seq: tables(seq, auditor=ForestAudit))
    rows.update(observe(log))
    rows.update(cutoff(rows))
    rows["forecasts"] = list(forecasts(log))
    frontier = []
    for e in log:
        if e["event"] != "select" or e["policy"] not in RULES:
            continue
        proof = e["analysis"]
        step = rows["steps"][e["step"] - 1]
        for row in proof["choices"]:
            chosen = proof["chosen"] == row["k"]
            if chosen:
                check(
                    (row["C"], row["physical_rows"], row["L"])
                    == (step["sync_us"], step["P"], step["L"]),
                    "selection vs physical work",
                )
            frontier.append(
                dict(
                    {k: e[k] for k in ("case_id", "step", "producer", "policy")},
                    **{k: proof[k] for k in ("t0", "t_D", "C0", "g", "H0")},
                    members=encode(proof["members"]),
                    **dict(row, ids=encode(row["ids"]), rows=encode(row["rows"])),
                    chosen=chosen,
                )
            )
    rows["frontier"] = frontier
    return rows
