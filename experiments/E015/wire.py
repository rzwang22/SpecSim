"""Closed-world schema for complete online-6 input trials, independent of the event reader."""

COMMON = set(
    "case_id seq t_us step event request_id work_id branch_id stage batch_id resource members deps".split()
)
PHASES = {"create", "ready", "start", "complete", "release"}
CALLBACKS = {
    "draft_read": "D",
    "pending": "D",
    "prepared": "D",
    **dict.fromkeys("target_read verdict accept retire commit".split(), "V"),
}
DETAIL = {
    "scenario": "protocol m admission admission_proxy resources costs routing mode batch_budget policy context",
    "arrival": "rank prompt prompt_tokens capacity limit budget max_depth goal phase_cap first_budget_us period_us",
    "enqueue": "",
    "decision": "a decision_id admitted cap counts deferred lower next_step offers prior q queue r rule slots_before u",
    "admit": "slot balance batch",
    "recycle": "slot balance batch",
    "stop": "prefix reason",
    "step": "balance slots draft target waiting prepared producer fallback",
    "route": "group prefixes H band natural chosen previous source charge changed",
    "receipt": "authorization control",
    "draft_read": "nodes snapshot status more",
    "pending": "node_id path parent_id producer reason score",
    "prepared": "",
    "select": "analysis allocations batch_budget picks idle producer rows policy score",
    "sent": "batch payload producer recipients",
    "target_read": "offset token",
    "verdict": "matched extra reason",
    "returned": "batch recipients source",
    "sync": "target verification v_done_us y_done_us d_ready_us",
    "accept": "node_id path producer round_id token",
    "retire": "node_id path producer round_id reason",
    "commit": "tokens prefix reason",
    "end": "covered",
    **dict.fromkeys(PHASES, ""),
}
DETAIL = {k: COMMON | set(v.split()) for k, v in DETAIL.items()}
START = {
    "W": {"duration_us", "destination"},
    "D": {"duration_us", "inputs"},
    "V": {"duration_us", "inputs", "rows", "execution"},
}
MEMBER = set("arrival enqueue admit recycle stop".split())


def inspect(log, key):
    step = 0
    jobs = {}
    released = {}
    for n, e in enumerate(log, 1):
        kind = e.get("event")
        if kind == "step":
            step += 1

        def need(ok, why):
            if not ok:
                raise ValueError((key, "seq", n, "step", step, why))

        need(
            kind in DETAIL
            and set(e)
            == DETAIL[kind] | (START.get(e.get("stage"), set()) if kind == "start" else set()),
            "fields",
        )
        need(
            type(e["step"]) == type(e["seq"]) == int and e["step"] == step and e["seq"] == n, "step/seq"
        )
        s = e["stage"]
        rid = e["request_id"]
        group = e["members"]
        need(
            type(group) == list and type(e["deps"]) == list and (rid is None or type(rid) == str),
            "identity",
        )
        if kind in PHASES or kind in CALLBACKS:
            need(
                s in START and s == CALLBACKS.get(kind, s) and e["work_id"] == f"{step}.A.{s}",
                "work binding",
            )
            k = e["work_id"]
            values = (s, group, e["resource"], e["deps"], e["batch_id"])
            if kind == "create":
                need(k not in jobs and all(p in released for p in e["deps"]), "creation")
                jobs[k] = values
            need(jobs.get(k) == values and 1 <= len(group) <= 2, "physical identity")
            if kind == "release":
                released[k] = n
            if kind in CALLBACKS:
                need(k in released, "premature callback")
            if kind in PHASES or kind == "prepared":
                need(
                    e["branch_id"] is None and rid == (group[0] if len(group) == 1 else None),
                    "batch fields",
                )
            else:
                need(rid in group and type(e["branch_id"]) == str, "branch")
        else:
            need(
                all(e[f] is None for f in ("stage", "resource", "batch_id", "work_id", "branch_id"))
                and not e["deps"],
                "logical fields",
            )
            need(
                (rid is not None) == (kind in MEMBER) and group == ([rid] if rid else []),
                "logical members",
            )
        if kind == "arrival":
            need(type(e["goal"]) == type(e["phase_cap"]) == int, "forest terms")
