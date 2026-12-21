"""Online-6 causal audit. Only the log and an external grant are visible here."""

from hashlib import sha256
from .batch_schema import COMMON
from .batch_stats import expect, check, encode, PHASES
from .context_replay import ContextAudit
from .outcomes import outcomes
from .service import observe


def fields(e):
    if e["stage"] == "W":
        check(e["event"] in PHASES, "switch lifecycle")
        more = {"destination", "duration_us"} if e["event"] == "start" else set()
    else:
        expect(e, stage=None, branch_id=None, request_id=None)
        more = set(
            "group prefixes H band previous natural chosen source changed charge".split()
            if e["event"] == "route"
            else ("authorization", "control")
        )
    check(set(e) == COMMON | more, "routing fields")


class RoutedAudit(ContextAudit):
    routed = True
    previous = None

    def __init__(self, log, plan):
        h = log[0].copy()
        expect(
            h,
            protocol="online-6",
            m=2,
            mode="single",
            batch_budget=4,
            policy="tree_rate",
            admission=dict(rule="fill", cap=None),
        )
        cfg = h.pop("routing")
        self.grants = {}
        self.auth = None
        if plan is not None:
            check(
                set(plan) == {"case", "input_sha", "actions"}
                and plan["case"] == h["case_id"]
                and type(plan["actions"]) == list
                and plan["actions"]
                and len(plan["input_sha"]) == 64
                and not set(plan["input_sha"]) - set("0123456789abcdef"),
                "authorization",
            )
            self.auth = sha256(encode(plan).encode()).hexdigest()
            for a in plan["actions"]:
                key = a["step"], a["stage"]
                check(
                    key not in self.grants
                    and type(key[0]) == int
                    and key[0] > 0
                    and key[1] in ("mode", "tree")
                    and set(a) == {"step", "stage", "members", "roots", "action"},
                    "grant key",
                )
                self.grants[key] = a
        rule = cfg["rule"]
        self.kind = rule["kind"]
        self.w = rule["mask"]
        self.fee = h["costs"]["W"]
        check(
            type(self.fee) == int
            and self.fee >= 0
            and type(self.w) == int
            and 0 <= self.w < 256
            and self.kind in ("mask", "alternate", "A", "S")
            and (not self.w or self.kind == "mask"),
            "parameters",
        )
        check(
            encode(cfg)
            == encode(
                dict(
                    version=1,
                    tau=self.fee,
                    authorization=self.auth,
                    rule=dict(kind=self.kind, mask=self.w),
                )
            ),
            "protocol",
        )
        check(h["context"]["quote"] == h["context"]["charge"], "Y only")
        for e in log:
            if e["work_id"] is not None:
                expect(e, work_id=f"{e['step']}.A.{e['stage']}")
        self.history_modes = []
        super().__init__([dict(h, protocol="online-5"), *log[1:]])

    def receive_grant(self, t, a, after):
        r = self.take("receipt", t, authorization=self.auth, control=a)
        check(after["seq"] + 1 == r["seq"], "receipt timing")
        return r

    def route(self, t, decision, group):
        j = self.number
        roots = [self.requests[i]["output"] for i in group]
        h = [self.prompt[i] + len(p) for i, p in zip(group, roots)]
        b = (4 if len(group) == 2 else 0) + sum(max(h) > v for v in (8, 16, 24))
        natural = self.kind
        if natural == "mask":
            natural = "S" if self.w & 2**b else "A"
        if natural == "alternate":
            natural = "A" if j % 2 else "S"
        grant = self.grants.pop((j, "mode"), None)
        tree = self.grants.get((j, "tree"))
        for a in (grant, tree):
            if a:
                check(a["members"] == group and a["roots"] == roots, "bindings")
        chosen = grant["action"] if grant else natural
        check(chosen in ("A", "S") and (chosen == "S" or not tree), "mode")
        change = bool(self.previous and self.previous != chosen)
        charge = self.fee if change else 0
        r = self.take(
            "route",
            t,
            group=group,
            prefixes=roots,
            H=h,
            band=b,
            natural=natural,
            chosen=chosen,
            previous=self.previous,
            source="forced" if grant else "rule",
            changed=change,
            charge=charge,
        )
        check(r["seq"] == decision["seq"] + 1, "pre-draft decision")
        if grant:
            r = self.receive_grant(t, grant, r)
        self.history_modes.append(chosen)
        self.previous = chosen
        self.mode = "single" if chosen == "S" else "ar_single"
        if charge:
            w = self.call("A", "W", t, self.barrier, after=r)
            expect(w.start, destination=chosen, duration_us=charge)
            self.barrier = [w.key]
            t, r = w.end, w.release
        return t, r

    def select(self, now, source, group):
        a = self.grants.pop((self.number, "tree"), None)
        if a:
            self.permit = dict(a, case=self.case)
        e, selected = super().select(now, source, group)
        if a:
            e = self.receive_grant(now, a, e)
        return e, selected


def _replay(events, plan=None):
    try:
        a = RoutedAudit(events, plan)
        works, steps, requests, totals = a.run()
        check(not a.grants and not a.permit, "unconsumed grants")
        reg = [dict(t_us=r["start_us"], work_id=r["work_id"], stage=r["stage"]) for r in works]
        busy = {s: sum(w["duration_us"] for w in works if w["stage"] == s) for s in "DVW"}
        modes = "".join(a.history_modes)
        return dict(
            registrations=reg,
            facts=outcomes(events),
            busy=busy,
            modes=modes,
            switches=sum(x != y for x, y in zip(modes, modes[1:])),
            tokens=observe(events)["slo_tokens"],
            bills=a.receipts,
            choices=a.choices,
            steps=steps,
            works=works,
            requests=requests,
        )
    except (TypeError, KeyError, IndexError, AttributeError, StopIteration) as exc:
        raise ValueError(("invalid routed evidence", str(exc))) from exc


def replay(events, plan=None):
    try:
        return _replay(events, plan)
    except ValueError as exc:
        import re

        match = re.search(r"seq (\d+)", str(exc))
        n = int(match.group(1)) if match else 1
        row = events[n - 1] if 0 < n <= len(events) else {}
        raise ValueError(
            (row.get("case_id"), "seq", n if match else None, "step", row.get("step"), str(exc))
        ) from exc
