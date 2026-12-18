"""Public asynchronous one-position protocol, with independent devices."""

from .decode import DraftTable
from .engine import Engine
from .policy import Plan, Stop, Work
from .verification import EOS, GreedyVerifier


def termination(view):
    for _, outcome in view.settled:
        if outcome in ("target_uncovered", "draft_uncovered"):
            return Stop(outcome)
    if view.prefix.endswith(EOS):
        return Stop("eos")
    if not view.remaining:
        return Stop("limit")


def one_position(view):
    if stop := termination(view):
        return stop
    rid = view.round_id
    batch = f"r{rid}"
    common = dict(batch=batch, members=(view.request_id,), round_id=rid, mode="ASYNC",
                  deps=tuple(key for key, _ in view.settled))

    def draft(parent):
        return Work(f"{batch}.D", "D", resource="draft", parent=parent, **common)

    def verify():
        return Work(f"{batch}.V", "V", resource="verify",
                    verify_paths=view.candidates[:1], **common)

    if not view.settled:
        return draft(view.candidates[0]), verify()
    if any(reason == "correction" for _, reason in view.settled):
        return draft(view.prefix)
    if view.prefix and view.candidates:
        return verify()
    return ()  # wait for the other device, without polling


def micro(*, target, old_us, reverse=False, case_id="async", drafts=None,
          verify_us=3000, restart_us=1000):
    plan = Plan.empty_request("R")
    plan.initial["R"] = ("a",)
    if drafts is None:
        drafts = {"": "ab", "a": "b", "z": "x"}

    def cost(work):
        if work.stage == "V":
            return verify_us
        return old_us if work.round_id == 1 else restart_us

    return Engine(case_id, plan, cost, GreedyVerifier(target, 2, bonus=False), [],
                  policy=one_position, draft_provider=DraftTable(drafts), limit=2,
                  audit=True, reverse=reverse).run()
