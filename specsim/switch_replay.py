"""switch-1 consumer. No scenario, timing data, package policy or simulator."""

from hashlib import sha256
from .staged_replay import Reader, encode, integer, require


class Consumer(Reader):
    def header(self):
        context = self.tariffs()
        self.resource = dict(W="switch", D1="draft", V="verify")
        self.device["W"] = dict.fromkeys(self.device["V"], 0)
        self.auth = self.head["authorization"]
        self.tau = self.head["tau"]
        self.used = False
        self.mode = None
        self.bits = dict.fromkeys("ICT", 0)
        self.actions = []
        require(
            integer(self.tau, 0) and self.rule in ("I", "T", "IT", "C", "CT", "A", "L"), "mode contract"
        )
        self.take(
            "scenario",
            m=2,
            batch_budget=4,
            protocol="switch-1",
            resources=self.resource,
            fees=self.d,
            context=context,
            tau=self.tau,
            authorization=self.auth,
            rule=self.rule,
        )

    def action(self, k, natural, **terms):
        frozen = terms["frozen"]
        flags = dict(
            I=not self.actions,
            C=any(not self.people[i]["tokens"] for i in self.group),
            T=max(x["remaining"] for x in frozen) == 1,
        )
        for t, v in flags.items():
            self.bits[t] += v
        ar = self.rule == "A" or any(v and t in self.rule for t, v in flags.items())
        chosen = "A" if ar else "L"
        forced = self.head["forced"]
        mode = ("L" if ar else "A") if forced else chosen
        change = self.mode not in (None, mode)
        cost = self.tau if change else 0
        self.take(
            "begin",
            slots=self.slots,
            frozen=frozen,
            triggers=flags,
            previous=self.mode,
            natural=chosen,
            action=mode,
            changed=change,
            charge=cost,
            forced=bool(forced),
        )
        if forced:
            grant = dict(
                case=self.case,
                stage="mode",
                step=self.step,
                slots=self.slots,
                members=self.group,
                roots=[x["root"] for x in frozen],
                action=mode,
            )
            require(not self.used and self.auth == sha256(encode([grant])).hexdigest(), "permit")
            self.take("receipt", grant=grant, authorization=self.auth)
            self.used = True
        self.actions.append(mode)
        self.mode = mode
        if cost:
            self.dispatch("W", dict(ticks=cost, width=0, n=0, pad=0), destination=mode)
        return "A" if mode == "A" else "D"

    def draft(self):
        queries = [
            dict(x, parent=x["root"], producer=None, parent_id=None) for x in self.frozen.values()
        ]
        price = self.draft_price("D1", queries)
        self.publish("D1", queries, price)
        if not self.gaps:
            win = self.optimum(price["ticks"])
            self.take("select", paid=price["ticks"], winner=win)
            return win["ids"]

    def results(self):
        require(self.used == (self.auth is not None), "unused permit")
        base = super().results()
        members = base["people"]
        admits = {x["request_id"]: x["t_us"] for x in self.events if x["event"] == "admit"}
        for i, p in members.items():
            d = p["delivery"]
            s = self.people[i]["t_us"]
            start = admits.get(i)
            p.update(
                arrival=s,
                admit=start,
                first=d[0] if d else None,
                last=d[-1] if d else None,
                stop=self.stopped[i][0],
                wait=start - s if start is not None else None,
                service=d[0] - start if d else None,
            )
        jobs = {k: self.device[k]["count"] for k in self.resource}
        busy = {k: self.device[k]["busy"] for k in self.resource}
        return dict(
            n=base["n"],
            people=members,
            physical=self.last,
            ticks=self.time,
            cutoff=self.time,
            jobs=jobs,
            busy=busy,
            idle=self.time - sum(busy.values()),
            rounds=len(self.actions),
            actions="".join(self.actions),
            switches=sum(a != b for a, b in zip(self.actions, self.actions[1:])),
            triggers=self.bits,
        )


def replay(events):
    try:
        return Consumer(events).run()
    except (KeyError, IndexError, TypeError, AttributeError, StopIteration, ZeroDivisionError) as exc:
        raise ValueError("malformed switch-1") from exc
