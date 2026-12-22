"""Versioned metered dispatch. A tariff can change how long frozen work occupies the device, never its choice."""

from copy import deepcopy
from functools import partial
from .staged import drive
from .switching import Switch, Permit, digest
from .switch_rules import RULES
from .forest import select_vectors

# The contract fixes checkpoints and the causal/ancestor layout (see docs/design/E018.md).
LAYOUT = "pythia-e012-fp32-eager-noKV-layout13-v1"


class Uncovered(ValueError):
    pass


def codes(text):
    ids = [0 if c == "␃" else ord(c) - 0xF0000 for c in text]
    if any(t < 0 or t >= 50277 or t == 0 and c != "␃" for t, c in zip(ids, text)):
        raise ValueError("integer encoding")
    return ids


def physical(stage, bindings, entries):
    if not bindings:
        return None
    rows = []
    for (i, source, prompt), x in zip(bindings, entries, strict=True):
        if i != x["request_id"]:
            raise ValueError("physical order")
        root = x["root" if stage == "D1" else "prefix"]
        rows.append([prompt + codes(root), [codes(z[len(root) :]) for z in x.get("paths", [])]])
    return [LAYOUT, stage, rows]


def compact(option):
    if option is None:
        return None
    return {k: option[k] for k in ("ids", "N", "T", "V", "S", "source", "r")}


class Metered(Switch):
    def __init__(self, *args, terms, lookup, decision, **kw):
        super().__init__(*args, **kw)
        self.terms, self.lookup = terms, lookup
        self.bindings = {}
        self.decision = decision

    def header(self):
        return dict(
            super().header(),
            protocol="priced-3"
            if self.decision is not None
            else "priced-2"
            if "secondary" in self.terms
            else "priced-1",
            terms=self.terms,
        )

    def notify(self, messages, closed):
        messages = tuple(messages)
        for _, r in messages:
            if "input_ids" in r:
                self.bindings[r["id"]] = [r["id"], r["source_id"], list(r["input_ids"])]
        return super().notify(messages, closed)

    def start(self, w):
        if w.stage == "S":
            if w.members != tuple(x["request_id"] for x in self.roots):
                raise ValueError("decision membership")
            return dict(source=self.ready["A"], decision_key=self.key, frozen=deepcopy(self.roots))
        info = super().start(w)
        if w.stage == "W":
            return info
        bindings = [deepcopy(self.bindings[i]) for i in w.members] if self.bindings else []
        batch = info["queries" if w.stage == "D1" else "inputs"]
        desc = physical(w.stage, bindings, batch)
        key = digest(desc) if desc else None
        value = self.terms["d_exec"] if w.stage == "D1" else info["execution"]["ticks"]
        if w.stage in self.terms["replace"]:
            if key not in self.lookup:
                raise Uncovered((w.stage, key))
            value = self.lookup[key]
        self.actual = value
        if w.stage == "D1":
            self.actual_d, self.key = value, key
        return dict(info, bindings=bindings, physical_key=key, charged=value)

    def latency(self, w):
        if w.stage == "S":
            return self.cost
        quoted = super().latency(w)
        return quoted if w.stage == "W" else self.actual

    def resolve(self, w, view, h):
        if self.decision is not None:
            cost = self.decision
            if type(cost) is dict:
                if self.key not in cost:
                    raise Uncovered(("S", self.key))
                cost = cost[self.key]
            self.emit("decision", source=w.id, key=self.key, cost=cost, frozen=deepcopy(self.roots))
            if cost:
                self.cost = cost
                self.snapshot = view, h
                self.submit("S", "A", (w.id,))
                return
        super().resolve(w, view, h)

    def complete(self, batch):
        if batch[0].stage == "S":
            view, h = self.snapshot
            del self.snapshot
            super().resolve(batch[0], view, h)
        else:
            super().complete(batch)

    def selected(self, w, view, h, win):
        # The legacy controller created this public view using only the D1 quote.
        _, detail = select_vectors("tree_rate", view, self.context.quote, h)
        runner = compact(detail["runner"])
        margin = win["N"] * runner["T"] - runner["N"] * win["T"] if runner else None
        self.emit(
            "select", paid=self.actual_d, quoted=self.paid, winner=win, runner=runner, margin=margin
        )
        self.bind_v(w, win)


def execute(
    requests,
    source,
    curve,
    d_quote,
    *,
    d_exec=None,
    rule="IT",
    case="example",
    deadlines=None,
    reverse=False,
    tau=0,
    block=None,
    replace=(),
    lookup=None,
    secondary=None,
    archive_v1=False,
    decision=None,
):
    if d_exec is None:
        d_exec = d_quote
    if (
        rule not in RULES
        or any(type(x) is not int or x <= 0 for x in (d_quote, d_exec))
        or type(tau) is not int
        or tau < 0
    ):
        raise ValueError("tariff")
    if replace not in ((), ("D1",), ("V",), ("D1", "V")):
        raise ValueError("stages")
    if replace:
        if type(block) is not int or block < 1 or type(lookup) is not dict:
            raise ValueError("measurement")
        if any(
            type(k) is not str
            or len(k) != 64
            or set(k) - set("0123456789abcdef")
            or type(v) is not int
            or v < 1
            for k, v in lookup.items()
        ):
            raise ValueError("measured price")
    elif block is not None or lookup is not None:
        raise ValueError("unused tariff")
    items = tuple(requests)
    if replace or any("input_ids" in r or "source_id" in r for r in items):
        for r in items:
            ids = r.get("input_ids")
            if (
                type(r.get("source_id")) is not str
                or not r["source_id"]
                or type(ids) is not list
                or len(ids) != r.get("prompt_tokens")
                or any(type(t) is not int or not 0 <= t < 50277 for t in ids)
            ):
                raise ValueError("binding")
    terms = dict(d_quote=d_quote, d_exec=d_exec, block=block, replace=list(replace))
    if not archive_v1:
        if secondary is not None:
            from .service import validate

            validate([r["id"] for r in items], secondary)
        terms["secondary"] = deepcopy(secondary)
    elif secondary is not None:
        raise ValueError("legacy projection")
    resources = dict(D1="draft", W="switch", V="verify")
    if decision is not None:
        keyed = type(decision) is dict
        if (
            archive_v1
            or (keyed and ("D1" not in replace or not decision or not decision.keys() <= lookup.keys()))
            or any(type(n) is not int or n < 0 for n in (decision.values() if keyed else [decision]))
        ):
            raise ValueError("decision tariff")
        terms["decision"] = "keyed" if keyed else decision
        resources["S"] = "control"
    ctl = partial(Metered, terms=terms, lookup=deepcopy(lookup), decision=deepcopy(decision))
    # The legacy validator requires an unused second-stage slot. No D2 can be dispatched.
    return drive(
        items,
        source,
        curve,
        dict(a=d_quote, b=1),
        rule,
        case,
        deadlines,
        reverse,
        None,
        ctl,
        resources,
        Permit(case, None),
        tau,
    )


def project(raw, old_fees):
    x = deepcopy(raw)
    h = x["events"][0]
    terms = h.pop("terms")
    if (
        "decision" in terms
        or terms["replace"]
        or not terms["d_quote"] == terms["d_exec"] == old_fees["a"]
    ):
        raise ValueError("not comparable")
    h.update(protocol="switch-1", fees=old_fees)
    for e in x["events"]:
        if e["event"] == "select":
            for k in ("quoted", "runner", "margin"):
                del e[k]
        if e["event"] == "start" and e["stage"] != "W":
            for k in ("charged", "bindings", "physical_key"):
                del e[k]
    return x
