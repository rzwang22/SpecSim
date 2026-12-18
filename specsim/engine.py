"""One event loop for all work graphs. SimPy owns the only clock."""

from dataclasses import replace
from math import inf

import simpy

from .policy import Observation, Plan, Stop, priority
from .state import Request


class Engine:
    def __init__(self, case_id, plan: Plan, latency, verifier, events, *,
                 policy=None, draft_provider=None, limit=None):
        self.env = simpy.Environment()
        self.case_id = case_id
        self.plan = plan
        self.jobs = dict(plan.jobs)
        self.policy = policy
        self.draft_provider = draft_provider
        self.limit = limit
        self.stopped = False
        if policy is not None and (self.jobs or len(plan.requests) != 1):
            raise ValueError("serial policy requires an empty single-request plan")
        self.latency = latency
        self.verifier = verifier
        self.events = events
        self.requests = {r: Request(r) for r in plan.requests}
        self.waiting = set(plan.jobs)
        self.ready = {}      # work ID -> ready time
        self.occupied = {}   # exclusive resource -> active work ID
        self.completed = set()
        self.canceled = set()
        self.finished = []   # notifications not yet settled
        self.snapshots = {}  # verifier input frozen at dispatch

    def emit(self, event, work=None, *, request_id=None, branch_id=None, **details):
        if self.policy is not None:
            details["round_id"] = work.round_id if work else None
        members = list(work.members) if work else [request_id]
        if len(members) == 1:
            request_id = members[0]
        if work and work.stage == "D":
            branch_id = work.parent
        self.events.append(dict(
            case_id=self.case_id, seq=len(self.events) + 1, t_us=self.env.now,
            event=event, work_id=work.id if work else None, request_id=request_id,
            members=members, batch_id=work.batch if work else None,
            stage=work.stage if work else None, resource=work.resource if work else None,
            deps=list(work.deps) if work else [], branch_id=branch_id, **details))

    def initialize(self):
        for rid, state in self.requests.items():
            self.emit("request", request_id=rid, branch_id="", prefix="")
            for path in self.plan.initial[rid]:
                state.pending[path] = None
                self.emit("pending", request_id=rid, branch_id=path[:-1],
                          path=path, reason="initial")
        selected = self.plan.selection
        if selected is not None:
            rows = {rid: 1 + len(paths) for rid, paths in selected.items()}
            total = sum(rows.values())
            batch = next(iter(self.jobs.values()))
            self.emit("select", batch, selection={r: list(p) for r, p in selected.items()},
                      candidate_nodes=sum(map(len, self.plan.initial.values())),
                      budget_rows=self.plan.budget_rows, rows_by_request=rows,
                      logical_rows=total, physical_rows=total)

    def resume(self, previous=None, outcome=None):
        """Ask for one successor only after all effects at this tick are visible."""
        if self.policy is None:
            return
        rid, = self.plan.requests
        state = self.requests[rid]
        round_id = 1 if previous is None else previous.round_id + (previous.stage == "V")
        view = Observation(self.env.now, rid, state.prefix, tuple(state.pending),
                           self.limit - len(state.prefix), round_id,
                           previous.id if previous else None, outcome)
        action = self.policy(view)
        if isinstance(action, Stop):
            for path in sorted(state.pending):
                state.retired[path] = state.pending.pop(path)
                self.emit("retire", previous, path=path, reason="request_stopped")
            self.stopped = True
            self.emit("stop", request_id=rid, prefix=state.prefix, reason=action.reason)
            return
        if (action.id in self.jobs or not self.completed.issuperset(action.deps)
                or action.members != (rid,) or action.round_id != round_id):
            raise ValueError("invalid dynamic work or dependency")
        self.jobs[action.id] = action
        self.waiting.add(action.id)
        self.emit("create", action, prefix=view.prefix, remaining=view.remaining,
                  candidates=list(view.candidates))

    def execute(self, key, duration):
        yield self.env.timeout(duration)
        self.finished.append(key)
        return key

    def snapshot(self, work):
        inputs = {}
        for rid in work.members:
            state = self.requests[rid]
            bindings = self.plan.consumes.get(work.id, {})
            if work.verify_paths is not None:
                paths = work.verify_paths
                if paths != tuple(state.pending):
                    raise ValueError("stale verification inputs")
            elif rid in bindings:
                source = self.jobs[bindings[rid]]
                if source.parent != state.prefix:
                    raise ValueError(f"{work.id} requires a draft at the next position")
                paths = (source.parent + source.token,)
            elif self.plan.selection is None:
                paths = tuple(sorted(p for p in state.pending if p[:-1] == state.prefix))
                if len(paths) != 1:
                    raise ValueError("single-position verification requires one candidate")
            else:
                paths = self.plan.selection[rid]
            inputs[rid] = (state.prefix, paths)
        self.snapshots[work.id] = inputs

    def lost_input(self, work):
        """Identify a known loss, leaving unknown or malformed inputs as errors."""
        if work.stage == "D":
            rid = work.members[0]
            state = self.requests[rid]
            if work.parent in state.retired:
                return rid, work.parent, state.retired[work.parent], "parent_retired"
        else:
            for rid, key in self.plan.consumes.get(work.id, {}).items():
                source = self.jobs[key]
                path = source.parent + source.token
                if self.requests[rid].pending.get(path) != key:
                    return rid, path, key, "draft_unavailable"
        return None

    def update_ready(self):
        # Resolve cancellation chains before arbitrating resources at this tick.
        while True:
            terminal = self.completed | self.canceled
            for key in sorted(self.waiting):
                work = self.jobs[key]
                if terminal.issuperset(work.deps):
                    self.waiting.remove(key)
                    self.ready[key] = self.env.now
                    self.emit("ready", work)
            changed = False
            for key in sorted(self.ready):
                work = self.jobs[key]
                lost = self.lost_input(work)
                if lost is None:
                    continue
                rid, path, producer, reason = lost
                if producer in self.canceled:
                    reason = "dependency_canceled"
                if work.stage == "D":
                    self.requests[rid].lose_output(work, started=False)
                del self.ready[key]
                self.canceled.add(key)
                self.emit("cancel", work, request_id=rid, path=path, producer=producer,
                          reason=reason)
                changed = True
            if not changed:
                return

    def dispatch(self):
        jobs = self.jobs
        self.update_ready()
        starts = {}
        for key in sorted(self.ready, key=lambda k: priority(jobs[k], self.ready[k])):
            work = jobs[key]
            if work.resource in self.occupied:
                continue
            if work.stage == "V":
                self.snapshot(work)
            else:
                self.requests[work.members[0]].begin(work)
            duration = self.latency(work)
            if type(duration) is not int or duration <= 0:
                raise ValueError("expected a positive integer duration in microseconds")
            del self.ready[key]
            self.occupied[work.resource] = key
            starts[key] = duration
            audit = {}
            for rid, producer in self.plan.consumes.get(work.id, {}).items():
                prefix, paths = self.snapshots[key][rid]
                if sum(p[:-1] == prefix for p in self.requests[rid].pending) > 1:
                    audit[rid] = dict(producer=producer, path=paths[0])
            self.emit("start", work, duration_us=duration, **({"inputs": audit} if audit else {}))
        # Change actual SimPy registration without changing queue arbitration.
        for key in self.plan.registration or starts:
            if key in starts:
                self.env.process(self.execute(key, starts[key]))

    def settle(self):
        batch = [self.jobs[k] for k in sorted(self.finished)]
        self.finished.clear()
        outcome = None
        for work in batch:
            self.emit("complete", work)
            del self.occupied[work.resource]
            self.emit("release", work)
            self.completed.add(work.id)
        for work in batch:
            if work.stage == "V":
                for rid, (prefix, paths) in self.snapshots.pop(work.id).items():
                    state = self.requests[rid]
                    if state.prefix != prefix:
                        raise ValueError("overlapping verification of a stale prefix")
                    verdict = self.verifier(rid, prefix, paths)
                    state.settle(work, verdict, self.emit)
                    outcome = verdict.reason
                    if self.policy is not None and state.prefix == prefix and outcome != "target_uncovered":
                        raise ValueError("verification made no progress")
        for work in batch:
            if work.stage == "D":
                state = self.requests[work.members[0]]
                if self.draft_provider is not None:
                    token = self.draft_provider(state.prefix, len(state.pending))
                    if token is None:
                        outcome = "draft_uncovered"
                        del state.drafts[work.id]
                        continue
                    work = replace(work, token=token)
                    self.jobs[work.id] = state.drafts[work.id] = work
                state.publish(work, self.emit)
        if self.policy is not None:
            previous, = batch
            self.resume(previous, outcome)

    def run(self):
        self.initialize()
        self.resume()
        self.dispatch()
        while self.occupied:
            if self.env.peek() == inf:
                raise RuntimeError("active work without a completion event")
            self.env.step()
            # Include all process initializations, timeouts and returns at now.
            while self.env.peek() == self.env.now:
                self.env.step()
            if self.finished:
                self.settle()
                self.dispatch()
        if self.waiting or self.ready or self.completed | self.canceled != self.jobs.keys():
            raise RuntimeError("deadlock or unsatisfied dependency")
        if self.policy is not None and not self.stopped:
            raise RuntimeError("dynamic request drained without a stop reason")
        return self.events
