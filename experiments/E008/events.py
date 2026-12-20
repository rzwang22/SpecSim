"""Closed input-side event contract. No imports from production schema or replayer."""

from collections import Counter
from experiments.E006.ledger import expect

HEADER = set(
    "case_id seq t_us event step request_id members work_id stage resource batch_id branch_id deps".split()
)
DETAIL = {
    "scenario": "protocol costs resources mode m",
    "arrival": "rank limit max_depth prompt capacity budget",
    "admit": "balance batch slot",
    "enqueue": "",
    "recycle": "balance batch slot",
    "step": "slots waiting balance draft target prepared fallback producer",
    "create": "",
    "ready": "",
    "complete": "",
    "release": "",
    "draft_read": "more nodes snapshot status",
    "pending": "path parent_id node_id reason score producer",
    "prepared": "",
    "select": "allocations batch_budget idle picks policy producer rows score",
    "sent": "batch recipients payload producer",
    "returned": "batch recipients source",
    "target_read": "offset token",
    "verdict": "extra matched reason",
    "gap": "confirmed offset reason",
    "sync": "d_ready_us target v_done_us verification y_done_us",
    "accept": "node_id path producer round_id token",
    "commit": "prefix reason tokens",
    "retire": "node_id path producer reason round_id",
    "discard": "producer reason selected",
    "stop": "prefix reason",
    "end": "covered",
}
PHYSICAL = {"create", "ready", "start", "complete", "release", "prepared"}
START = dict(D="inputs", V="execution inputs rows", X="payload source", Y="source")
GLOBAL = {"scenario", "step", "select", "sent", "returned", "sync", "end"}


def verify_events(ref, rows, stream, policy):
    sd = policy != "ar_single"
    publications, roots = {}, {}
    targets = {(t, r): root for t, r, root, *_ in ref["records"].get("verdict", [])}
    verdicts = {}
    expected_pending = Counter()
    observed_pending = Counter()
    running = set()
    synced = set()
    released = set()
    selections = set()
    expected_discards = {}
    schedule = {s["step"]: s for s in rows["steps"]}
    groups = {i: g for i, _, _, _, g in ref["works"]}
    for e in stream:
        kind, t, r, i = e["event"], e["t_us"], e["request_id"], e["step"]
        job, stage = e["work_id"], e["stage"]

        def require(ok, field):
            if not ok:
                raise ValueError(f"step {i} request {r!r} seq {e['seq']} {kind} {field}")

        require(kind == "start" or kind in DETAIL, "event")
        names = "duration_us " + START[stage] if kind == "start" else DETAIL[kind]
        if kind == "scenario" and sd:
            names += " batch_budget policy"
        if kind == "arrival" and sd:
            names += " goal phase_cap"
        if kind == "select" and policy in ("trim", "efficiency"):
            names += " analysis"
        if kind == "draft_read" and "provided" in e:
            names += " provided"
        require(
            e.keys() == HEADER.union(names.split()),
            f"fields {sorted(e.keys() ^ HEADER.union(names.split()))}",
        )
        if not job:
            expect(e, members=[] if r is None else [r], resource=None, batch_id=None)
        if kind in GLOBAL:
            expect(e, request_id=None)
        if kind in PHYSICAL:
            expect(e, request_id=groups[i][0] if len(groups[i]) == 1 else None)
        if kind not in ("pending", "draft_read", "target_read", "verdict", "accept", "commit", "retire"):
            expect(e, branch_id=None)
        if kind == "admit":
            running.add(r)
            expect(e, balance=-len(running))
        elif kind == "recycle":
            require(r in running, "not admitted")
            running.remove(r)
            expect(e, balance=-len(running))
        elif kind == "release":
            released.add(job)
        elif kind == "step":
            require(running == set(groups[i]), "residency")
        elif kind == "draft_read":
            root = roots[i, r] = e["snapshot"]["prefix"]
            gap = ref["requests"][r]["stop_reason"] == "draft_uncovered" and schedule[i]["sync_us"] is None
            expect(
                e,
                branch_id=root,
                more=False,
                status="draft_uncovered" if gap else "hit" if e["nodes"] else "miss",
            )
            supplied = ref["requests"][r]["gap_offset"] - len(root) if gap else 0
            if supplied:
                expect(e, provided=supplied)
            else:
                require("provided" not in e, "provided")
            if not gap and schedule[i]["sync_us"] is None:
                expected_discards[r] = [n["node_id"] for n in e["nodes"]]
            for node in e["nodes"]:
                publications[i, r, node["path"]] = node
                expected_pending[i, r, node["path"]] += 1
        elif kind == "pending":
            token = (i, r, e["path"])
            observed_pending[token] += 1
            require(token in publications, "unknown path")
            node = publications[token]
            expect(
                e,
                score=node["score"],
                node_id=node["node_id"],
                parent_id=node["parent_id"],
                branch_id=roots[i, r],
                reason="draft_complete",
            )
        elif kind == "prepared":
            require(expected_pending == observed_pending, "unpublished candidates")
        elif kind == "select":
            selections.add(i)
        elif kind == "create" and stage == "X":
            require(i in selections, "send before selection")
        elif kind in ("sent", "returned"):
            expect(e, batch="A", recipients=groups[i])
            if kind == "returned":
                expect(e, t_us=schedule[i]["sync_us"])
        elif kind == "verdict":
            verdicts[i, r] = e
        elif kind == "sync":
            synced.add(i)
        elif kind == "target_read":
            # The final verdict is already bound to the independently inferred roots.
            expect(e, branch_id=targets[t, r])
        elif kind in ("accept", "commit", "retire") and job:
            require(i in synced, "before sync")
            expect(e, branch_id=verdicts[i, r]["branch_id"])
            if kind == "commit":
                expect(e, reason=verdicts[i, r]["reason"])
            if kind == "accept":
                node = publications[i, r, e["path"]]
                expect(e, node_id=node["node_id"], token=e["path"][-1], round_id=node["round_id"])
        elif kind == "discard":
            require(r in expected_discards, "unexpected discard")
            expect(e, selected=expected_discards.pop(r), reason="scenario_uncovered")
        if job and kind not in PHYSICAL - {"prepared"}:
            require(job in released, "before release")
    if expected_pending != observed_pending or expected_discards or running:
        raise ValueError("incomplete publication, discard or residency")
