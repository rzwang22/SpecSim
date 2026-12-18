"""Physical batches on the common Engine. Decisions run only on release."""

from .batch_data import Member
from .e001 import fixed_latency
from .engine import Engine
from .policy import Plan, Work, label


class BatchController:
    def __init__(self, members, resources, registrations):
        self.members = members
        self.resources = resources
        self.registrations = registrations
        self.step = 0
        self.inputs = {}
        self.active = []

    def register(self, now, work):
        self.registrations.append(dict(t_us=now, work_id=work.id, stage=work.stage))

    def initialize(self, engine):
        self.engine = engine
        for rid, member in self.members.items():
            engine.emit("arrival", request_id=rid, limit=member.limit)
            if member.limit:
                self.active.append(rid)
            else:
                engine.emit("stop", request_id=rid, prefix="", reason="limit")
        self.advance()

    def advance(self):
        if not self.active:
            self.engine.stopped = True
            self.engine.emit("end")
            return
        self.step += 1
        self.submit("D")

    def submit(self, stage, deps=()):
        self.engine.submit(Work(f"{self.step}.A.{stage}", stage, "A", tuple(self.active),
                                deps, self.resources[stage], round_id=self.step))

    def start(self, work):
        frozen = []
        for rid in work.members:
            member = self.members[rid]
            state = self.engine.requests[rid]
            if work.stage == "D":
                frozen.append(member.draft_input(state, work))
            else:
                frozen.append(member.verification_input(state, work))
        self.inputs[work.id] = tuple(frozen)
        if work.stage == "D":
            return dict(inputs=[s.record() for s in frozen])
        return dict(inputs=frozen, rows=sum(i["rows"] for i in frozen))

    def complete(self, batch):
        work, = batch
        engine = self.engine
        for rid, snapshot in zip(work.members, self.inputs.pop(work.id), strict=True):
            member = self.members[rid]
            state = engine.requests[rid]
            if work.stage == "D":
                if member.publish(state, work, snapshot, engine.emit) == "draft_uncovered":
                    raise ValueError("draft_uncovered")
            else:
                verdict = member.verify(state, work, snapshot, engine.emit)
                reason = member.commit(state, work, verdict, engine.emit)
                if reason:
                    self.active.remove(rid)
                    engine.emit("stop", request_id=rid, prefix=state.prefix, reason=reason)
        if work.stage == "D":
            self.submit("V", (work.id,))
        else:
            self.advance()


def simulate(requests, *, mode="single", m=1, d=2, v=5, case_id="batch", registrations=None):
    if mode != "single" or type(m) is not int or m <= 0:
        raise ValueError("expected single batch of positive capacity")
    ids = tuple(label(r["id"], "id") for r in requests)
    if len(set(ids)) != len(ids) or sum(bool(r["limit"]) for r in requests) > m:
        raise ValueError("duplicate request ID or capacity exceeded")
    members = {r["id"]: Member(r) for r in requests}
    resources = {"D": "draft", "V": "verify"}
    ctl = BatchController(members, resources, [] if registrations is None else registrations)
    plan = Plan(ids, {rid: () for rid in ids}, {}, (), None, None, {})
    return Engine(case_id, plan, fixed_latency({"D": d, "V": v}), None, [], controller=ctl).run()
