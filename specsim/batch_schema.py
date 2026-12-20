"""Closed event vocabulary for dynamic single batches and their AR control.

Allow no extra pre-decision data or out-of-band charges. The causal replayer
separately validates required fields, nested snapshots, membership and values.
"""
COMMON = set("seq event case_id stage step t_us work_id request_id members batch_id resource deps branch_id".split())
DETAIL = {
    "scenario": "costs m mode order resources",
    "arrival": "budget capacity limit max_depth prompt",
    "enqueue": "", "admit": "balance batch slot", "recycle": "balance batch slot",
    "step": "balance draft fallback prepared producer slots target waiting",
    "create": "", "ready": "", "complete": "", "release": "",
    "draft_read": "more nodes snapshot status provided",
    "pending": "node_id parent_id path producer reason score",
    "prepared": "", "select": "allocations analysis batch_budget idle picks policy producer rows score",
    "sent": "batch payload producer recipients", "target_read": "offset token",
    "verdict": "extra matched reason", "returned": "batch recipients source",
    "sync": "d_ready_us target v_done_us verification y_done_us",
    "accept": "node_id path producer round_id token", "commit": "prefix reason tokens",
    "retire": "node_id path producer reason round_id", "gap": "confirmed offset reason",
    "discard": "producer reason selected", "stop": "prefix reason", "end": "covered",
}
START = {"D": "inputs", "X": "source payload", "V": "inputs rows execution", "Y": "source"}


def check_fields(e, dynamic, online=False, decisions=False):
    kind = e["event"]
    if decisions and kind == "decision":
        allowed = ("decision_id next_step rule cap slots_before queue r q u lower a admitted "
                   "deferred prior counts offers")
    else:
        allowed = ("duration_us " + START[e["stage"]]) if kind == "start" else DETAIL[kind]
    if online and kind == "scenario":
        allowed = "costs m mode protocol resources" + (" admission" if decisions else "")
    if online and kind == "arrival":
        allowed += " rank"
    if dynamic and kind == "scenario":
        allowed += " batch_budget policy"
    if dynamic and kind == "arrival":
        allowed += " goal phase_cap"
    extra = e.keys() - COMMON - set(allowed.split())
    if extra:
        raise ValueError(f"invalid batch trace: seq {e['seq']} undeclared {kind} fields {sorted(extra)}")
