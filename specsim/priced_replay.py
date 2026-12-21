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
        self.bindings = {}
        self.real = None
        require(
            set(t) == {"d_quote", "d_exec", "block", "replace"}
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
            kw.update(protocol="priced-1", terms=self.terms)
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
            self.actual = charge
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
            for i, p in x["people"].items():
                a, b = [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)][
                    self.people[i]["rank"]
                ]
                late = [max(0, t - p["arrival"] - a - j * b) for j, t in enumerate(p["delivery"])]
                p["tiered"] = dict(
                    late=late,
                    max_late=max(late, default=0),
                    first_late=next((j for j, t in enumerate(late, 1) if t), None),
                )
        return x


def replay(events, ledger=None):
    try:
        reader = Reader(events)
        reader.ledger = {} if ledger is None else ledger
        return reader.run()
    except (KeyError, IndexError, TypeError, AttributeError, StopIteration, ZeroDivisionError) as exc:
        raise ValueError("malformed priced-1") from exc
