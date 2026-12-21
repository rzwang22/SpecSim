"""Consume staged-1 events only. No clock, trace, policy, proposal or billing imports."""

from hashlib import sha256
from fractions import Fraction
from itertools import combinations
import json


def encode(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def require(ok, where):
    if not ok:
        raise ValueError(where)


def integer(v, n=1):
    return type(v) is int and v >= n


def replay(events):
    try:
        return Reader(events).run()
    except (KeyError, IndexError, TypeError, AttributeError, StopIteration, ZeroDivisionError) as exc:
        raise ValueError("broken staged-1 record") from exc


class Reader:
    def __init__(self, events):
        self.events = events
        self.case = events[0]["case_id"]
        self.at = self.time = self.step = self.last = 0
        self.people = {}
        self.slots = [None, None]
        self.wait = []
        self.group = []
        self.prev = None
        self.stopped = {}
        self.gaps = {}
        self.resource = dict(D1="draft", D2="draft", V="verify")
        self.device = {k: dict(busy=0, count=0, pad=0, width=0, positions=0) for k in self.resource}
        self.selected = [0, 0]
        self.accepted = [0, 0]
        self.gains = 0

    @property
    def head(self):
        return self.events[self.at]

    def take(self, kind, i=None, branch=None, work=False, **details):
        e = self.head
        members = self.group if work else [i] if i else []
        stage = self.stage if work else None
        want = dict(
            seq=self.at + 1,
            t_us=self.time,
            step=self.step,
            case_id=self.case,
            event=kind,
            request_id=members[0] if len(members) == 1 else i,
            members=members,
            branch_id=branch,
            stage=stage,
            resource=self.resource.get(stage),
            work_id=self.prev if work else None,
            batch_id="A" if work else None,
            deps=self.deps if work else [],
            **details,
        )
        require(
            encode(e) == encode(want),
            (
                self.case,
                self.at + 1,
                self.step,
                kind,
                e["event"],
                [k for k in want if want[k] != e.get(k)],
            ),
        )
        self.at += 1
        return e

    def tariffs(self):
        h = self.head
        self.rule = h["rule"]
        self.grid = h["context"]["charge"]
        self.d = h["fees"]
        require(
            type(self.d) is dict
            and type(self.grid) is list
            and all(type(x) is list and len(x) == 2 for x in self.grid),
            "context",
        )
        require(
            len(self.grid) == 8
            and all(integer(t) and s in ("bin", "global", "member", "fixed") for t, s in self.grid),
            "rate",
        )
        if "a" in self.d:
            require(
                set(self.d) in ({"a", "b"}, {"a", "b", "total"})
                and all(integer(x) for x in self.d.values())
                and self.d.get("total", sum(self.d.values())) == self.d["a"] + self.d["b"],
                "split",
            )
        else:
            require(
                set(self.d)
                == {f"D{k}/{m}/{b}" for k in (1, 2) for m in range(1, 2 * k + 1) for b in range(4)}
                and all(type(x) in (list, tuple) and len(x) == 2 for x in self.d.values())
                and all(integer(t) and s in ("bin", "count", "global") for t, s in self.d.values()),
                "D table",
            )
        c = dict(bins=[8, 16, 24], unit="ticks", charge=self.grid, quote=self.grid)
        c["sha256"] = sha256(encode(c)).hexdigest()
        return c

    def header(self):
        c = self.tariffs()
        require(self.rule in ("U", "A", "L", "F"), "rule")
        self.take(
            "scenario",
            m=2,
            batch_budget=4,
            protocol="staged-1",
            resources=self.resource,
            fees=self.d,
            rule=self.rule,
            context=c,
        )

    def arrivals(self, until, inclusive=True):
        opened = self.time
        while self.head["event"] == "arrival":
            a = self.head
            t = a["t_us"]
            if not inclusive:
                require(t > opened, "arrival after dispatch")
            if t > until or t == until and not inclusive:
                break
            self.time = t
            i = a["request_id"]
            require(
                isinstance(i, str)
                and i
                and i not in self.people
                and integer(t, 0)
                and isinstance(a["prompt"], str)
                and integer(a["limit"], 0)
                and all(integer(a[k]) for k in ("first_budget_us", "period_us", "prompt_tokens")),
                "arrival",
            )
            self.take(
                "arrival",
                i,
                rank=len(self.people),
                limit=a["limit"],
                max_depth=2,
                budget=3,
                capacity=4,
                phase_cap=0,
                goal=0,
                prompt=a["prompt"],
                prompt_tokens=a["prompt_tokens"],
                first_budget_us=a["first_budget_us"],
                period_us=a["period_us"],
            )
            self.people[i] = dict(a, root="", rd=1, tokens=[])
            if a["limit"]:
                self.take("enqueue", i)
                self.wait.append(i)
            else:
                self.stop(i, "limit")
        self.time = until

    def stop(self, i, reason):
        self.stopped[i] = (self.time, reason)
        self.take("stop", i, reason=reason, prefix=self.people[i]["root"])
        if i in self.slots:
            j = self.slots.index(i)
            self.slots[j] = None
            self.take("recycle", i, batch="A", balance=self.slots.count(None) - 2, slot=j)

    def boundary(self):
        self.arrivals(self.time)
        while self.wait and None in self.slots:
            j = self.slots.index(None)
            i = self.wait.pop(0)
            self.slots[j] = i
            self.take("admit", i, batch="A", slot=j, balance=self.slots.count(None) - 2)
        self.group = [i for i in self.slots if i]
        if not self.group:
            return False
        self.step += 1
        self.take(
            "step",
            target="A",
            draft=None,
            slots=dict(A=self.slots, B=[None, None]),
            balance=-len(self.group),
            waiting=self.wait,
            fallback=False,
            prepared=False,
            producer=None,
        )
        self.frozen = {}
        for i in self.group:
            p = self.people[i]
            k = len(p["root"])
            self.frozen[i] = dict(
                request_id=i,
                root=p["root"],
                remaining=p["limit"] - k,
                H=p["prompt_tokens"] + k,
                round_id=p["rd"],
            )
        self.pool = {i: {} for i in self.group}
        return True

    def action(self, k, natural, **terms):
        a = self.head["action"]
        require(type(a) is bool if k == "extend" else a in ("A", "D"), "action type")
        self.take("begin" if k == "begin" else "extension", action=a, natural=natural, **terms)
        if self.head["event"] == "receipt":
            self.take(
                "receipt",
                grant=dict(
                    case=self.case,
                    step=self.step,
                    stage=k,
                    members=self.group,
                    roots=[self.frozen[i]["root"] for i in self.group],
                    action=a,
                ),
            )
        else:
            require(a == natural, "unauthorized")
        return a

    def dispatch(self, k, q, **inputs):
        self.stage = k
        self.deps = [self.prev] if self.prev else []
        self.prev = f"{self.step}.A.{k}"
        self.take("create", work=True)
        # Only a completion callback can submit its successor before same-tick arrivals.
        if self.deps and self.deps[0].startswith(f"{self.step}."):
            self.arrivals(self.time)
        self.take("ready", work=True)
        start = self.take("start", work=True, duration_us=q["ticks"], **inputs)
        self.arrivals(self.time + q["ticks"], False)
        self.take("complete", work=True)
        end = self.take("release", work=True)
        r = self.device[k]
        r["count"] += 1
        r["busy"] += end["t_us"] - start["t_us"]
        r["width"] += q["S"] if k == "V" else q["width"]
        r["positions"] += q["mS"] if k == "V" else q["width"] * q["n"]
        r["pad"] += q["pad"]
        self.last = self.time

    def draft_price(self, k, queries):
        lengths = [q["H"] + int(k == "D2") for q in queries]
        width = max(lengths)
        n = len(lengths)
        b = min(3, (width - 1) // 8)
        if "a" in self.d:
            key = (
                "b"
                if k == "D2"
                else "total"
                if "total" in self.d and all(x["remaining"] == 1 for x in queries)
                else "a"
            )
            t, src = self.d[key], "fixed"
        else:
            t, src = self.d[f"{k}/{n}/{b}"]
        return dict(width=width, n=n, band=b, source=src, ticks=t, pad=n * width - sum(lengths))

    def publish(self, k, queries, q):
        self.dispatch(k, q, queries=queries, quote=q)
        pending = {}
        for x in queries:
            i, p = x["request_id"], x["parent"]
            nodes = self.head["nodes"]
            self.take("read", i, p, True, query=x, nodes=nodes)
            if nodes is None:
                self.gaps[i] = "draft_uncovered"
                self.take("gap", i, p, True, offset=len(p), confirmed=x["root"], reason=self.gaps[i])
                continue
            require(isinstance(nodes, list) and len(nodes) <= (2 if k == "D1" else 1), "width")
            capacity = 1000 if k == "D1" else self.pool[i][p][0]
            for path, mass in nodes:
                require(
                    isinstance(path, str)
                    and path
                    and path[:-1] == p
                    and integer(mass, 0)
                    and (i, path) not in pending,
                    "bad edge",
                )
                capacity -= mass
                pending[i, path] = mass, x["parent_id"]
            require(capacity >= 0, "mass")
        if self.gaps:
            return
        count = len(pending)
        while pending:
            e = self.head
            i, p = e["request_id"], e["path"]
            mass, parent = pending.pop((i, p))
            self.take(
                "pending",
                i,
                p[:-1],
                True,
                node_id=self.prev + "/" + p,
                parent_id=parent,
                path=p,
                score=mass,
                producer=self.prev,
                reason="draft_complete",
                round_id=self.people[i]["rd"],
            )
            self.pool[i][p] = mass, self.prev
        self.take("published", work=True, count=count)

    def v(self, order, paths):
        h = [self.frozen[i]["H"] for i in order]
        r = [1 + sum(a == i for a, p in paths) for i in order]
        width = max(a + t - 1 for a, t in zip(h, r))
        b = min(3, (width - 1) // 8)
        m = len(r)
        ticks, via = self.grid[4 * (m - 1) + b]
        return dict(
            H=h,
            r=r,
            L=sum(r),
            P=sum(r),
            S=width,
            mS=m * width,
            head=m * width,
            pad=m * (width + 1) - sum(h) - sum(r),
            ticks=ticks,
            band=b,
            source=via,
            fallback=via in ("global", "member"),
        )

    def optimum(self, paid, relaxed=False, *, exclude=None):
        order = sorted(self.group, key=lambda i: self.people[i]["rank"])
        nodes = {}
        for i in order:
            x = self.frozen[i]
            for p, (q, s) in self.pool[i].items():
                depth = len(p) - len(x["root"])
                if not q or p.endswith("␃") or depth >= x["remaining"]:
                    continue
                nodes[i, p] = q
                if relaxed and x["remaining"] > 2:
                    nodes[i, p + "*"] = q
        top = win = None
        entries = sorted(nodes, key=lambda u: (order.index(u[0]), len(u[1]), u[1]))
        for size in range(3):
            for paths in combinations(entries, size):
                if any(p[:-1] != self.frozen[i]["root"] and (i, p[:-1]) not in paths for i, p in paths):
                    continue
                if exclude is not None and [list(z) for z in paths] == exclude:
                    continue
                v = self.v(order, paths)
                n = 1000 * len(order) + sum(nodes[z] for z in paths)
                t = paid + v["ticks"]
                key = (-Fraction(n, t), t, size, [entries.index(z) for z in paths])
                if top is None or key < top:
                    top = key
                    win = dict(
                        N=n,
                        T=t,
                        ids=[list(z) for z in paths],
                        r=v["r"],
                        source=v["source"],
                        S=v["S"],
                        V=v["ticks"],
                    )
        return win

    def draft(self):
        qs = [dict(x, parent=x["root"], producer=None, parent_id=None) for x in self.frozen.values()]
        a = self.draft_price("D1", qs)
        self.publish("D1", qs, a)
        if self.gaps:
            return
        paid = a["ticks"]
        win = self.optimum(paid)
        qs = [
            dict(x, parent=p, producer=self.prev, parent_id=self.prev + "/" + p)
            for i, x in self.frozen.items()
            if x["remaining"] >= 2
            for p in sorted(self.pool[i])
            if not p.endswith("␃")
        ]
        extra = upper = None
        natural = False
        reason = "ineligible"
        if qs:
            extra = self.draft_price("D2", qs)
            cap = self.optimum(paid + extra["ticks"], True)
            upper = [cap["N"], cap["T"]]
            natural = self.rule == "F"
            reason = "fixed"
            if self.rule == "U":
                natural = cap["N"] * win["T"] > win["N"] * cap["T"]
                reason = "opportunity" if natural else "bounded"
        run = self.action("extend", natural, shallow=win, extra=extra, upper=upper, reason=reason)
        if run:
            require(bool(qs), "no physical parent")
            self.publish("D2", qs, extra)
            if self.gaps:
                return
            paid += extra["ticks"]
            full = self.optimum(paid)
            self.gains += full["N"] * win["T"] > win["N"] * full["T"]
            win = full
        self.take(
            "select",
            paid=paid,
            winner=win,
            rho2=[win["N"], win["T"]] if run else None,
            missing=None if run else "stopped" if qs else "ineligible",
        )
        return win["ids"]

    def edge(self, i, p):
        w = self.pool[i][p][1]
        return dict(path=p, node_id=w + "/" + p, producer=w, round_id=self.people[i]["rd"])

    def verify(self, sd, paths):
        bill = self.v(self.group, paths)
        inputs = []
        sources = []
        for i, x in self.frozen.items():
            selected = [p for j, p in paths if j == i]
            sources.append([self.pool[i][p][1] for p in selected])
            inputs.append(
                dict(
                    request_id=i,
                    round_id=x["round_id"],
                    prefix=x["root"],
                    remaining=x["remaining"],
                    budget=3,
                    producer=f"{self.step}.A.D1" if sd else None,
                    paths=selected,
                    rows=1 + len(selected),
                    selected=[self.edge(i, p)["node_id"] for p in selected],
                )
            )
            for p in selected:
                self.selected[len(p) - len(x["root"]) - 1] += 1
        self.dispatch("V", bill, execution=bill, inputs=inputs, sources=sources, rows=bill["L"])
        results = {}
        for x in inputs:
            i, root = x["request_id"], x["prefix"]
            cursor = root
            hits = []
            while True:
                token = self.head["token"]
                require(isinstance(token, str) and len(token) <= 1, "target")
                self.take("target_read", i, root, True, offset=len(cursor), token=token)
                if not token:
                    reason = "target_uncovered"
                    self.gaps[i] = reason
                    break
                if cursor + token not in x["paths"]:
                    reason = (
                        "correction"
                        if any(p[:-1] == cursor for p in x["paths"])
                        else "bonus"
                        if hits
                        else "ar"
                    )
                    break
                cursor += token
                hits.append(cursor)
            self.take("verdict", i, root, True, matched=hits, extra=token, reason=reason)
            if not token:
                self.take("gap", i, None, True, reason=reason, confirmed=cursor, offset=len(cursor))
            results[i] = hits, cursor + token, reason
        if sd:
            self.take("returned", batch="A", source=self.prev, recipients=self.group)
        self.take(
            "sync",
            verification=self.prev,
            target="A",
            d_ready_us=None,
            v_done_us=self.time,
            y_done_us=self.time if sd else None,
        )
        for i, (hits, end, reason) in results.items():
            x = self.people[i]
            root = x["root"]
            for n, p in enumerate(hits):
                self.take("accept", i, root, True, token=p[-1], **self.edge(i, p))
                self.accepted[n] += 1
            if root != end:
                self.take(
                    "commit", i, root, True, prefix=end, tokens=list(end[len(root) :]), reason=reason
                )
            rest = set(self.pool[i])
            while rest:
                p = self.head["path"]
                require(p in rest and p[:-1] not in rest, "retirement")
                rest.remove(p)
                why = (
                    "resolved"
                    if end.startswith(p)
                    else "round_closed"
                    if p.startswith(end)
                    else "prefix_conflict"
                )
                self.take("retire", i, root, True, reason=why, **self.edge(i, p))
            x["tokens"].extend([self.time] * (len(end) - len(root)))
            x["root"] = end
            x["rd"] += 1
            if i in self.gaps:
                self.stop(i, self.gaps[i])
            elif end.endswith("␃"):
                self.stop(i, "eos")
            elif len(end) == x["limit"]:
                self.stop(i, "limit")

    def close(self):
        self.arrivals(self.time)
        for i in self.people:
            if i in self.stopped:
                continue
            if self.stage == "D2" and i in self.group:
                ordered = sorted(self.pool[i])
                self.take(
                    "discard",
                    i,
                    producer=f"{self.step}.A.D1",
                    selected=[self.edge(i, p)["node_id"] for p in ordered],
                    reason="scenario_uncovered",
                )
                for p in ordered:
                    self.take(
                        "retire", i, self.people[i]["root"], reason="request_stopped", **self.edge(i, p)
                    )
            self.stop(i, self.gaps.get(i, "scenario_uncovered"))

    def run(self):
        self.header()
        while self.head["event"] != "end":
            if not self.wait and not any(self.slots):
                require(self.head["event"] == "arrival", "idle")
                self.time = self.head["t_us"]
            if not self.boundary():
                continue
            sd = (
                self.action(
                    "begin", "A" if self.rule == "A" else "D", frozen=list(self.frozen.values())
                )
                == "D"
            )
            paths = self.draft() if sd else []
            if not self.gaps:
                self.verify(sd, paths)
            if self.gaps:
                self.close()
                break
        self.take("end", covered=not self.gaps)
        require(
            self.at == len(self.events)
            and self.people.keys() == self.stopped.keys()
            and all(a["t_us"] <= b["t_us"] for a, b in zip(self.events, self.events[1:])),
            "drain",
        )
        return self.results()

    def results(self):
        rows = {}
        n = dict(observed=len(self.people), eligible=0, complete=0, ttft=0)
        for i, x in self.people.items():
            end, reason = self.stopped[i]
            s = x["t_us"]
            t = x["tokens"]
            due = s + x["first_budget_us"]
            p = x["period_us"]
            late = [max(0, z - due - k * p) for k, z in enumerate(t)]
            first = next((j + 1 for j, z in enumerate(late) if z), None)
            complete = bool(x["limit"]) and reason in ("limit", "eos")
            overdue = bool(x["limit"]) and not complete and self.time > due + len(t) * p
            state = (
                "zero"
                if not x["limit"]
                else ("late" if first else "pass")
                if complete
                else "censored_miss"
                if first or overdue
                else "unknown"
            )
            n["ttft"] += bool(t)
            n["eligible"] += bool(x["limit"])
            n["complete"] += complete
            rows[i] = dict(
                state=state,
                observed=end - s,
                count=len(t),
                delivery=t,
                ttft=t[0] - s if t else None,
                response=end - s if complete else None,
                late=late,
                first_late=first or (len(t) + 1 if overdue else None),
                max_late=max(late, default=0),
                overdue=overdue,
            )
        return dict(
            n=n,
            people=rows,
            ticks=self.time,
            cutoff=self.time,
            physical=self.last,
            rounds=self.device["V"]["count"],
            expanded=self.device["D2"]["count"],
            improved=self.gains,
            selected=self.selected,
            accepted=self.accepted,
            used=self.accepted[1],
            deep=self.selected[1],
            physical_jobs=self.device,
        )
