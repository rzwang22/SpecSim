"""Pure online-5 event replay. No trace files, simulator, solver or fitting imports."""

from fractions import Fraction
from hashlib import sha256
import json
from .batch_stats import check, expect, encode
from .budget_replay import rebuild_selection
from .forest_replay import ForestAudit
from .service import observe


def bill(cells, h, r):
    lengths = [x - 1 + n for x, n in zip(h, r, strict=True)]
    width = max(lengths)
    b = 0 if width <= 8 else 1 if width <= 16 else 2 if width <= 24 else 3
    ticks, source = cells[(len(h) - 1) * 4 + b]
    t = len(h) * width
    return dict(
        H=h,
        r=r,
        L=sum(r),
        P=sum(r),
        S=width,
        mS=t,
        head=t,
        pad=t - sum(lengths),
        band=b,
        ticks=ticks,
        source=source,
        fallback=source in ("member", "global"),
    )


def menu(policy, items, ids, roots, params, budget):
    room = budget - len(ids)
    yield ()
    if policy == "root_only":
        return
    if policy == "efficiency":
        available = sorted(items, key=lambda a: (-a[3], params[a[0]]["rank"], a[1]))
        chosen = ()
        taken = dict.fromkeys(ids, 0)
        for z in available:
            rid, path, depth, q = z
            if not room:
                break
            if taken[rid] + 1 >= params[rid]["budget"]:
                continue
            taken[rid] += 1
            room -= 1
            if len(path) == params[rid]["limit"]:
                continue
            chosen += (z,)
            yield chosen
        return
    stack = [(0, ())]
    while stack:
        start, group = stack.pop()
        if len(group) == room:
            continue
        for j in range(start, len(items)):
            z = items[j]
            rid, path, d, q = z
            if len(path) >= params[rid]["limit"] or "␃" in path:
                continue
            seen = {y[1] for y in group if y[0] == rid}
            if len(seen) + 1 >= params[rid]["budget"] or d > 1 and path[:-1] not in seen:
                continue
            yield group + (z,)
            stack.append((j + 1, group + (z,)))


class ContextAudit(ForestAudit):
    def __init__(self, stream, permit=None):
        self.permit = permit
        header = stream[0].copy()
        expect(header, protocol="online-5")
        cells = header.pop("context").copy()
        claimed = cells.pop("sha256")
        check(
            set(cells) == {"unit", "bins", "quote", "charge"}
            and cells["unit"] == "ticks"
            and cells["bins"] == [8, 16, 24],
            "tariff schema",
        )
        check(
            sha256(json.dumps(cells, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            == claimed,
            "curve digest",
        )
        self.cells = cells
        for grid in [cells["quote"], cells["charge"]]:
            check(
                len(grid) == 8
                and all(
                    type(t) is int and t > 0 and s in ("member", "fixed", "global", "bin")
                    for t, s in grid
                ),
                "curve",
            )
        costs = header["costs"]
        proxy = dict(D=0 if header["mode"] == "ar_single" else costs["D"], V=costs["V"]["us"])
        check(
            encode(header.pop("admission_proxy")) == encode(proxy) and costs["X"] == costs["Y"] == 0,
            "proxy",
        )
        self.prompt = {}
        self.receipts = []
        self.choices = []
        legacy = [dict(header, protocol="online-4")]
        for e in stream[1:]:
            if e["event"] == "arrival":
                e = e.copy()
                size = e.pop("prompt_tokens")
                check(type(size) is int and size > 0, "prompt length")
                self.prompt[e["request_id"]] = size
            legacy.append(e)
        super().__init__(legacy)

    def invoice(self, e):
        h = [self.prompt[m["request_id"]] + len(m["prefix"]) for m in e["inputs"]]
        r = [1 + len(m["selected"]) for m in e["inputs"]]
        row = bill(self.cells["charge"], h, r)
        expect(e, execution=row, duration_us=row["ticks"], rows=sum(r))
        self.receipts.append(row)

    def select(self, now, source, group):
        e = self.take("select", now, producer=source, policy=self.policy, batch_budget=self.budget)
        check(
            self.nodes.keys() == set(group) and e["seq"] > self.prepared_seq[self.number],
            "publication barrier",
        )
        ids = sorted(group, key=lambda i: self.params[i]["rank"])
        roots = {i: self.requests[i]["output"] for i in ids}
        h = [self.prompt[i] + len(roots[i]) for i in ids]
        cells = self.cells["quote"]
        t0 = self.steps[-1]["start_us"]
        c0 = now + bill(cells, h, [1] * len(ids))["ticks"]
        g = now - t0 + min(v[0] for v in cells)
        items = [
            (i, n["path"], len(n["path"]) - len(roots[i]), n["score"])
            for i in ids
            for n in self.nodes[i]
            if n["score"]
        ]
        items.sort(key=lambda x: (self.params[x[0]]["rank"], x[2], x[1]))

        def due(i, j):
            return (
                self.params[i]["t_us"]
                + self.terms[i]["first_budget_us"]
                + (len(roots[i]) + j) * self.terms[i]["period_us"]
            )

        rows = []
        for chosen in menu(self.policy, items, ids, roots, self.params, self.budget):
            r = [1 + sum(z[0] == i for z in chosen) for i in ids]
            v = bill(cells, h, r)
            c = now + v["ticks"]
            ok = [i for i in ids if i not in self.missed and due(i, 0) >= c]
            urgent = [j for j, (i, p, d, q) in enumerate(chosen) if i in ok and due(i, d) < c0 + g]
            rows.append(
                dict(
                    ids=[[i, p] for i, p, d, q in chosen],
                    key=[[self.params[i]["rank"], d, p] for i, p, d, q in chosen],
                    r=r,
                    k=len(chosen),
                    C=c,
                    T=c - t0,
                    N=1000 * len(ids) + sum(q for i, p, d, q in chosen if p[-1] != "␃"),
                    M=len(set(ids) - self.missed) - len(ok),
                    W=sum(chosen[j][3] for j in urgent),
                    protected=ok,
                    urgent=urgent,
                    V=v["ticks"],
                    S=v["S"],
                    source=v["source"],
                )
            )

        def rank(x):
            return (
                x["M"] if self.policy in ("deadline_tree", "tree_guard") else 0,
                -x["W"] if self.policy == "deadline_tree" else 0,
                Fraction(-x["N"], x["T"]),
                x["T"],
                x["k"],
                x["key"],
            )

        rows.sort(key=rank)
        first = rows[0]
        reps = {}
        for r in rows:
            reps.setdefault(tuple(r["r"]), r)
        reason, gap = "only", 0
        if len(rows) > 1:
            second = rows[1]
            idx = next(j for j, (a, b) in enumerate(zip(rank(first), rank(second))) if a != b)
            reason = ["M", "W", "ratio", "T", "k", "canonical"][idx]
            gap = [
                second["M"] - first["M"],
                first["W"] - second["W"],
                first["N"] * second["T"] - second["N"] * first["T"],
                second["T"] - first["T"],
                second["k"] - first["k"],
                1,
            ][idx]
        proof = dict(
            order=ids,
            H=h,
            C0=c0,
            g=g,
            H0=c0 + g,
            t0=t0,
            t_D=now,
            count=len(rows),
            representatives=[reps[i] for i in sorted(reps)],
            winner=first,
            runner=rows[1] if len(rows) > 1 else None,
            reason=reason,
            gap=gap,
        )
        if self.permit and self.number == self.permit["step"]:
            plan = self.permit
            check(
                plan["case"] == e["case_id"]
                and list(group) == plan["members"]
                and [roots[i] for i in group] == plan["roots"],
                "authorization",
            )
            (first,) = [x for x in rows if x["ids"] == plan["action"]]
            if self.routed:
                proof["natural"] = dict(proof)
            proof.update(winner=first, reason="forced", gap=0)
            self.permit = None
        expect(e, analysis=proof)
        check(
            [[p["request_id"], p["path"]] for p in e["picks"]] == first["ids"]
            and all(p["phase"] == 2 for p in e["picks"]),
            "chosen",
        )
        fields, selected = rebuild_selection(
            e["picks"],
            source,
            "custom",
            self.budget,
            self.nodes,
            self.params,
            self.requests,
            self.ordinal,
            self.costs,
        )
        expect(e, **fields)
        self.nodes.clear()
        self.choices.append(proof)
        return e, selected


def _replay(log, permit=None):
    try:
        a = ContextAudit(log, permit)
        works, steps, requests, stats = a.run()
        check(a.permit is None, "unconsumed authorization")
        regs = [dict(t_us=r["start_us"], stage=r["stage"], work_id=r["work_id"]) for r in works]
        terms = observe(log)
        from .outcomes import outcomes

        obs = outcomes(log)
        people = obs["people"]
        late = {i: p["first_late"] for i, p in people.items() if p["first_late"] is not None}
        lat = {i: p["response"] for i, p in people.items() if p["response"] is not None}
        first = {i: p["ttft"] for i, p in people.items() if p["ttft"] is not None}
        n = len(lat)
        summary = dict(
            ok=sorted(lat.keys() - late.keys()),
            late=late,
            ttft=first,
            latency=lat,
            mean=sum(lat.values()) / n if n else None,
            p95=sorted(lat.values())[(95 * n - 1) // 100] if n else None,
            drain=stats["drain_us"],
            hits=stats["accepted"],
            D=stats["D_calls"],
            V=stats["V_calls"],
            D_cost=stats["D_busy_us"],
            V_cost=stats["V_busy_us"],
            **{k: sum(r[k] for r in a.receipts) for k in ("mS", "L", "pad", "fallback")},
        )
        return dict(
            summary=summary,
            **(
                {"diagnostic": obs}
                if not stats["covered"] or len(lat) != len(requests) or not n
                else {}
            ),
            registrations=regs,
            works=works,
            steps=steps,
            tokens=terms["slo_tokens"],
            choices=a.choices,
            bills=a.receipts,
            decisions=[e for e in log if e["event"] == "decision"],
            price=log[0]["context"]["sha256"],
        )
    except (KeyError, TypeError, IndexError, StopIteration, AttributeError) as e:
        raise ValueError(("incomplete online-5 evidence", str(e))) from e


def reconstruct(log):
    return _replay(log)
