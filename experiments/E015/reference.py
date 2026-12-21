"""Standard library input audit for online-6. No engine, event replay, training or policy imports."""

from hashlib import sha256
from functools import cache
from experiments.E014.reference import original, estimate, CFG, band, canon, check, same, verify as walk
from .independent import TR


def digest(v):
    return sha256(canon(v)).hexdigest()


@cache
def material(f, g):
    text, size, y, pool = original()
    args = []
    terms = {}
    for j, s in enumerate("ABCD"):
        i = f + s
        t, p = CFG["terms"][g][j]
        terms[i] = dict(first_budget_us=t, period_us=p)
        drafts = {y[i][:k]: list(pool[i, y[i][:k]]) for k in range(12)}
        scores = {p: list(pool[i, p].items()) for p in drafts}
        args.append(
            dict(
                id=i,
                prompt=text[i],
                prompt_tokens=size[i],
                private_target=y[i],
                limit=12,
                depth=2,
                capacity=4,
                budget=3,
                method="tree",
                arrival_us=CFG["arrival"][j],
                goal=0,
                phase_cap=0,
                drafts=drafts,
                scores=scores,
            )
        )
    return args, terms


class Routing:
    def __init__(self, k, w, case, plan, offline, flip):
        b, d, g, f, t, r = k
        self.params = (b, d, g, "Y", f, "tree_rate")
        self.tau = t
        self.case = case
        self.rule = dict(kind=r, mask=w)
        self.modes = ""
        self.visits = [0] * 8
        self.wait = {}
        self.path = []
        self.actions = []
        self.jobs = {}
        self.plan = plan
        self.offline = offline
        self.flip = flip
        self.auth = digest(plan) if plan else None
        check(bool(offline or flip) == (plan is not None), "external authority")
        self.used = False
        self.force = None

    def begin(self, first, expect):
        expect(
            first,
            routing=dict(tau=self.tau, version=1, rule=self.rule, authorization=self.auth),
            resources=dict(D="draft", V="verify", X="link", Y="link", W="switch"),
        )

    def choose(self, take, j, t, group, prefix, size, barrier):
        h = [size[i] + len(prefix[i]) for i in group]
        b = band(max(h)) + 4 * (len(group) - 1)
        self.visits[b] += 1
        r = self.rule["kind"]
        natural = (
            "AS"[(self.rule["mask"] // (2**b)) % 2]
            if r == "mask"
            else "SA"[j % 2]
            if r == "alternate"
            else r
        )
        prev = self.modes[-1:] or None
        roots = [prefix[i] for i in group]
        self.force = None
        grant = None
        common = dict(step=j, members=group, roots=roots)
        if self.offline:
            domain, path = self.offline
            mode, picks = path[j - 1]
            grant = dict(common, stage="mode", action=mode)
            if mode == "S" and domain == "J":
                self.force = dict(common, stage="tree", action=list(map(list, picks)))
        elif self.flip and not self.used and natural == "S":
            self.used = True
            grant = dict(common, stage="mode", action="A")
        choice = grant["action"] if grant else natural
        change = j > 1 and choice != prev
        fee = self.tau if change else 0
        barrier = take(
            j,
            "route",
            after=barrier,
            t_us=t,
            group=group,
            prefixes=roots,
            H=h,
            band=b,
            previous=prev,
            natural=natural,
            chosen=choice,
            source="forced" if grant else "rule",
            changed=change,
            charge=fee,
        )
        if grant:
            self.actions.append(grant)
            barrier = take(j, "receipt", after=barrier, t_us=t, control=grant, authorization=self.auth)
        self.modes += choice
        return choice == "A", barrier, fee

    def sent(self, take, j, t, barrier, group, draft, paths):
        if self.force:
            self.actions.append(self.force)
            barrier = take(
                j, "receipt", after=barrier, t_us=t, control=self.force, authorization=self.auth
            )
        return take(
            j,
            "sent",
            after=barrier,
            t_us=t,
            producer=draft,
            batch="A",
            recipients=group,
            payload=[dict(request_id=i, selected=[draft + "/" + p for p in paths[i]]) for i in group],
        )

    def evidence(self, e, prefix, turns):
        ev = e["event"]
        rid = e["request_id"]
        wid = e["work_id"]
        if ev == "arrival":
            check(e["goal"] == e["phase_cap"] == 0, "forest terms")
        if ev == "create":
            check(wid not in self.jobs, "identity")
            self.jobs[wid] = [e[k] for k in ("stage", "members", "deps", "resource", "batch_id")]
        if ev in ("draft_read", "pending", "prepared", "accept", "verdict", "commit", "target_read"):
            s = "D" if ev in ("draft_read", "pending", "prepared") else "V"
            check(
                wid == str(e["step"]) + ".A." + s
                and self.jobs[wid]
                == [e[k] for k in ("stage", "members", "deps", "resource", "batch_id")],
                "callback",
            )
            if ev != "prepared":
                check(prefix[rid] == e["branch_id"], "branch")
        if ev == "draft_read":
            check(e["status"] == "hit" and e["more"] is False, "status")
        if ev == "pending":
            p = e["path"][:-1]
            check(
                e["parent_id"] == (wid + "/" + p if p != prefix[rid] else None)
                and e["reason"] == "draft_complete",
                "parent",
            )
        if ev == "select":
            d = e["producer"]
            pool = original()[-1]
            groups = []
            for i in e["analysis"]["order"]:
                paths = pool[i, prefix[i]]
                selected = [p for a, p in e["analysis"]["winner"]["ids"] if a == i]
                groups.append(
                    dict(
                        request_id=i,
                        root=prefix[i],
                        producer=d,
                        round_id=turns[i],
                        candidates=[d + "/" + p for p in sorted(paths)],
                        cap=3,
                        goal=0,
                        phase_cap=0,
                        phase_left=0,
                        final_left=0,
                        rows=1 + len(selected),
                        selected=[d + "/" + p for p in selected],
                        score=sum(paths[p] for p in selected),
                    )
                )
            same(groups, e["allocations"], "allocation")
            same(sum(g["score"] for g in groups), e["score"], "score")

    def retire(self, e, draft, pre, post, tid):
        p = e["path"]
        reason = (
            "resolved"
            if post.startswith(p)
            else "round_closed"
            if p.startswith(post)
            else "prefix_conflict"
        )
        same(
            [e[k] for k in ("branch_id", "producer", "node_id", "round_id", "reason")],
            [pre, draft, draft + "/" + p, tid, reason],
            "retire",
        )

    def finish(self, stamp, late, counters, t):
        b, d, g, _, f, _ = self.params
        if self.plan:
            args, terms = material(f, g)
            sha = digest(
                dict(
                    requests=args,
                    d=d,
                    curve=dict(cells=estimate(b)),
                    tau=self.tau,
                    rule=self.rule,
                    deadlines=terms,
                    case=self.case,
                )
            )
            same(self.plan, dict(case=self.case, input_sha=sha, actions=self.actions), "input bound")
        if self.offline:
            dom, sequence = self.offline
            check(len(sequence) == len(self.path), "path length")
            for (m, p), mode, group in zip(sequence, self.modes, self.path, strict=True):
                check(
                    mode == m
                    and sorted((i, x) for i, r, xs in group for x in xs) == sorted(map(tuple, p)),
                    "witness actions",
                )
        people = {}
        for i, times in stamp.items():
            start, period = CFG["terms"][g]["ABCD".index(i[-1])]
            late_by = max([0] + [v - start - n * period for n, v in enumerate(times)])
            check(len(times) == 12 and (late_by > 0) == (i in late), "latency")
            people[i] = dict(
                count=len(times),
                first_late=late.get(i),
                overdue=False,
                max_late=late_by,
                state="late" if late_by else "pass",
                ttft=times[0],
                response=times[-1],
                observed=times[-1],
                wait=self.wait[i],
            )
        result = dict(
            people=people,
            modes=self.modes,
            visits=self.visits,
            unused=[i for i, n in enumerate(self.visits) if not n],
            switches=self.modes.count("AS") + self.modes.count("SA"),
            busy={s: counters[s + "_cost"] for s in "DVW"},
            calls={s: counters[s] for s in "DVW"},
            hits=counters["hits"],
            ok=sorted(set(people) - late.keys()),
            wait=max(self.wait.values()),
            drain=t,
            path=digest(self.path),
        )
        for name in ("ttft", "response"):
            a = sorted(x[name] for x in people.values())
            result[name] = [sum(a) / len(a), a[(95 * len(a) - 1) // 100]]
        return result


def verify(k, w, raw, case=None, offline=None, flip=False):
    case = case or "online/" + "-".join(map(str, k))
    check(set(raw) == {"events", "registrations", "plan"}, "raw schema")
    try:
        from .wire import inspect
        inspect(raw["events"],case)
        a = Routing(k, w, case, raw["plan"], offline, flip)
        return walk(case, raw["events"], raw["registrations"], routing=a)
    except (KeyError, TypeError, IndexError, StopIteration, AttributeError) as exc:
        raise ValueError(("input audit", case, str(exc))) from exc
