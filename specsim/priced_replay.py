"""priced-1 event consumer. No policy, calibration, candidate source or simulator."""

from hashlib import sha256
from .switch_replay import Consumer, encode, integer, require


def tokens(s):
    out = [0 if c == "␃" else ord(c) - 983040 for c in s]
    require(all(0 < t < 50277 or t == 0 and c == "␃" for t, c in zip(out, s)), "token")
    return out


class Reader(Consumer):
    def header(self):
        self.terms = t = self.head["terms"]
        self.version = self.head["protocol"]
        require(self.version in ("priced-1", "priced-2", "priced-3"), "version")
        self.split = self.version == "priced-3"
        if self.split:
            s = t["decision"]
            require(integer(s, 0) or (s == "keyed" and "D1" in t["replace"]), "decision")
        self.secondary = t.get("secondary")
        if self.secondary is not None:
            require(
                type(self.secondary) is dict
                and all(
                    type(m) is dict
                    and set(m) == {"first_budget_us", "period_us"}
                    and all(integer(v) for v in m.values())
                    for m in self.secondary.values()
                ),
                "deadline field",
            )
        self.bindings = {}
        self.real = None
        require(
            set(t)
            == {"d_quote", "d_exec", "block", "replace"}
            | ({"secondary"} if self.version != "priced-1" else set())
            | ({"decision"} if self.split else set())
            and integer(t["d_exec"])
            and integer(t["d_quote"])
            and self.head["fees"] == dict(a=t["d_quote"], b=1),
            "tariff",
        )
        require(
            self.head["authorization"] is None
            and (
                t["replace"] == []
                and t["block"] is None
                or integer(t["block"])
                and t["replace"] in (["D1"], ["V"], ["D1", "V"])
            ),
            "protocol",
        )
        super().header()

    def take(self, kind, *args, **kw):
        if kind == "scenario":
            if self.split:
                self.resource["S"] = "control"
                self.device["S"] = dict.fromkeys(self.device["V"], 0)
            kw.update(protocol=self.version, terms=self.terms)
        return super().take(kind, *args, **kw)

    def dispatch(self, k, q, **inputs):
        if k == "W":
            return super().dispatch(k, q, **inputs)
        e = next(
            self.events[n]
            for n in range(self.at, len(self.events))
            if self.events[n]["event"] == "start"
        )
        binds = e["bindings"]
        require(type(binds) is list, "bindings")
        if self.real is None:
            self.real = bool(binds)
        require(self.real == bool(binds), "incomplete binding")
        key = None
        if binds:
            rows = []
            for (i, src, prompt), m in zip(
                binds, inputs["queries" if k == "D1" else "inputs"], strict=True
            ):
                require(
                    i == m["request_id"]
                    and isinstance(src, str)
                    and src
                    and type(prompt) is list
                    and len(prompt) == self.people[i]["prompt_tokens"]
                    and all(integer(x, 0) and x < 50277 for x in prompt),
                    "row",
                )
                require(self.bindings.setdefault(i, (src, prompt)) == (src, prompt), "identity")
                p = m["root" if k == "D1" else "prefix"]
                rows.append([prompt + tokens(p), [tokens(z[len(p) :]) for z in m.get("paths", ())]])
            key = sha256(encode(["pythia-e012-fp32-eager-noKV-layout13-v1", k, rows])).hexdigest()
        charge = self.terms["d_exec"] if k == "D1" else q["ticks"]
        if k in self.terms["replace"]:
            charge = e["charged"]
            require(
                key
                and integer(charge)
                and self.ledger.setdefault((self.terms["block"], key), charge) == charge,
                "conflicting physical cost",
            )
        if k == "D1":
            self.actual, self.dk = charge, key
        super().dispatch(
            k, dict(q, ticks=charge), bindings=binds, physical_key=key, charged=charge, **inputs
        )

    def draft(self):
        qs = [dict(x, parent=x["root"], producer=None, parent_id=None) for x in self.frozen.values()]
        q = self.draft_price("D1", qs)
        self.publish("D1", qs, q)
        if self.gaps:
            return
        d = q["ticks"]
        if self.split:
            cost = self.terms["decision"]
            if cost == "keyed":
                cost = self.head["cost"]
                require(
                    integer(cost, 0)
                    and self.ledger.setdefault((self.terms["block"], self.dk, "S"), cost) == cost,
                    "S price",
                )
            roots = list(self.frozen.values())
            self.take("decision", source=self.prev, key=self.dk, cost=cost, frozen=roots)
            if cost:
                super().dispatch(
                    "S",
                    dict(ticks=cost, width=0, n=0, pad=0),
                    source=self.prev,
                    decision_key=self.dk,
                    frozen=roots,
                )
        w = self.optimum(d)
        u = self.optimum(d, exclude=w["ids"])
        margin = w["N"] * u["T"] - u["N"] * w["T"] if u else None
        self.take("select", paid=self.actual, quoted=d, winner=w, runner=u, margin=margin)
        return w["ids"]

    def results(self):
        x = super().results()
        if self.real:
            x["sources"] = {i: s for i, (s, p) in self.bindings.items()}
            x["path"] = []
            for e in self.events:
                if e["event"] == "begin":
                    slots = e["slots"]
                if e["event"] == "start" and e["stage"] == "V":
                    x["path"].append([slots, [[a["prefix"], a["paths"]] for a in e["inputs"]]])
        budgets = self.secondary
        if self.real and self.version == "priced-1" and len(self.people) == 4:
            # Only this archived protocol projected a second four-column table.
            budgets = {
                i: dict(first_budget_us=a, period_us=b)
                for i, (a, b) in zip(
                    self.people,
                    [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)],
                    strict=True,
                )
            }
        if budgets is not None:
            require(
                self.people.keys() <= budgets.keys()
                and (self.gaps or self.people.keys() == budgets.keys()),
                "secondary domain",
            )
            for i, p in x["people"].items():
                a, b = budgets[i]["first_budget_us"], budgets[i]["period_us"]
                late = [max(0, t - p["arrival"] - a - j * b) for j, t in enumerate(p["delivery"])]
                p["tiered"] = dict(
                    late=late,
                    max_late=max(late, default=0),
                    first_late=next((j for j, t in enumerate(late, 1) if t), None),
                )
                if p["response"] is None:
                    item = p["tiered"]
                    zero = self.people[i]["limit"] == 0
                    miss = not zero and self.time - p["arrival"] > a + len(late) * b
                    if miss and item["first_late"] is None:
                        item["first_late"] = len(late) + 1
                    item["overdue"] = miss
                    item["state"] = (
                        "zero" if zero else "unknown" if item["first_late"] is None else "censored_miss"
                    )
        return x


def replay(events, ledger=None):
    try:
        reader = Reader(events)
        reader.ledger = {} if ledger is None else ledger
        return reader.run()
    except (KeyError, IndexError, TypeError, AttributeError, StopIteration, ZeroDivisionError) as exc:
        raise ValueError("malformed priced-1") from exc
