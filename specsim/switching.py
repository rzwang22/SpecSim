"""The mode boundary and optional paid switch share the staged controller."""

from copy import deepcopy
from hashlib import sha256
import json
from .staged import Staged, drive
from .switch_rules import RULES, View, decide


def digest(x):
    return sha256(
        json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def control(begin, action):
    return dict(
        case=begin["case_id"],
        step=begin["step"],
        stage="mode",
        slots=begin["slots"],
        members=[x["request_id"] for x in begin["frozen"]],
        roots=[x["root"] for x in begin["frozen"]],
        action=action,
    )


class Permit:
    """Only one decision can be overridden in an authorized rerun."""

    def __init__(self, case, plan):
        self.case = case
        self.left = plan is not None
        if plan is None:
            self.authorization = None
            return
        if type(plan) is not list or len(plan) != 1 or type(plan[0]) is not dict:
            raise ValueError("expected one reversal")
        a = plan[0]
        if (
            set(a) != {"case", "stage", "step", "slots", "members", "roots", "action"}
            or a["case"] != case
            or a["stage"] != "mode"
            or type(a["step"]) is not int
            or a["step"] < 1
            or a["action"] not in ("A", "L")
        ):
            raise ValueError("mode identity")
        self.grant = a
        self.authorization = digest(plan)

    def claim(self, j, slots, roots, natural):
        if not self.left or self.grant["step"] != j:
            return None
        expected = control(
            dict(case_id=self.case, step=j, slots=slots, frozen=roots), "A" if natural == "L" else "L"
        )
        if self.grant != expected:
            raise ValueError("reversal state")
        self.left = False
        return expected


class Switch(Staged):
    previous = None

    def header(self):
        return dict(
            protocol="switch-1", rule=self.rule, tau=self.tau, authorization=self.permits.authorization
        )

    def launch(self, deps, prepared):
        self.freeze(prepared)
        slots = list(self.slots["A"])
        view = View(
            self.previous is None,
            tuple(len(r["root"]) for r in self.roots),
            tuple(r["remaining"] for r in self.roots),
        )
        natural = decide(self.rule, view)
        grant = self.permits.claim(self.step, slots, self.roots, natural)
        action = grant["action"] if grant else natural
        changed = self.previous is not None and self.previous != action
        charge = self.tau if changed else 0
        self.emit(
            "begin",
            slots=slots,
            frozen=self.roots,
            triggers=view.triggers(),
            previous=self.previous,
            natural=natural,
            action=action,
            forced=bool(grant),
            changed=changed,
            charge=charge,
        )
        if grant:
            self.emit("receipt", grant=grant, authorization=self.permits.authorization)
        self.previous = action
        self.ar = action == "A"
        self.paid = 0
        self.submit("W" if charge else "V" if self.ar else "D1", "A", deps)

    def start(self, w):
        if w.stage == "W":
            if w.members != self.group("A"):
                raise ValueError("changed switch batch")
            return dict(destination=self.previous)
        return super().start(w)

    def latency(self, w):
        return self.tau if w.stage == "W" else super().latency(w)

    def complete(self, batch):
        (w,) = batch
        if w.stage == "W":
            self.submit("V" if self.ar else "D1", "A", (w.id,))
        else:
            super().complete(batch)

    def selected(self, w, view, h, win):
        if w.stage != "D1":
            raise ValueError("only first layer")
        self.emit("select", winner=win, paid=self.paid)
        self.bind_v(w, win)


def execute(
    requests,
    source,
    curve,
    fees,
    rule="IT",
    case="example",
    deadlines=None,
    reverse=False,
    plan=None,
    tau=0,
):
    if rule not in RULES or type(tau) is not int or tau < 0:
        raise ValueError("switch config")
    plan = deepcopy(plan)
    return drive(
        requests,
        source,
        curve,
        fees,
        rule,
        case,
        deadlines,
        reverse,
        plan,
        Switch,
        dict(D1="draft", V="verify", W="switch"),
        Permit(case, plan),
        tau,
    )
