"""One event loop for all work graphs. SimPy owns the only clock."""

from math import inf

import simpy

from .policy import Plan, priority
from .state import Request


class Engine:
    def __init__(self, case_id, plan: Plan, latency, verifier, events):
        self.env = simpy.Environment()
        self.case_id = case_id
        self.plan = plan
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
                state.pending.add(path)
                self.emit("pending", request_id=rid, branch_id=path[:-1],
                          path=path, reason="initial")
        selected = self.plan.selection
        if selected is not None:
            rows = {rid: 1 + len(paths) for rid, paths in selected.items()}
            total = sum(rows.values())
            batch = next(iter(self.plan.jobs.values()))
            self.emit("select", batch, selection={r: list(p) for r, p in selected.items()},
                      candidate_nodes=sum(map(len, self.plan.initial.values())),
                      budget_rows=self.plan.budget_rows, rows_by_request=rows,
                      logical_rows=total, physical_rows=total)

    def execute(self, key, duration):
        yield self.env.timeout(duration)
        self.finished.append(key)
        return key

    def snapshot(self, work):
        inputs = {}
        for rid in work.members:
            state = self.requests[rid]
            if self.plan.selection is None:
                paths = tuple(sorted(p for p in state.pending if p[:-1] == state.prefix))
                if len(paths) != 1:
                    raise ValueError("single-position verification requires one candidate")
            else:
                paths = self.plan.selection[rid]
            inputs[rid] = (state.prefix, paths)
        self.snapshots[work.id] = inputs

    def dispatch(self):
        jobs = self.plan.jobs
        for key in sorted(self.waiting):
            work = jobs[key]
            if self.completed.issuperset(work.deps):
                self.waiting.remove(key)
                self.ready[key] = self.env.now
                self.emit("ready", work)
        starts = {}
        for key in sorted(self.ready, key=lambda k: priority(jobs[k], self.ready[k])):
            work = jobs[key]
            if work.stage == "D" and work.parent in self.requests[work.members[0]].retired:
                del self.ready[key]
                self.canceled.add(key)
                self.emit("cancel", work, reason="parent_retired")
                continue
            if work.resource in self.occupied:
                continue
            duration = self.latency(work)
            if type(duration) is not int or duration <= 0:
                raise ValueError("expected a positive integer duration in microseconds")
            if work.stage == "V":
                self.snapshot(work)
            else:
                self.requests[work.members[0]].begin(work)
            del self.ready[key]
            self.occupied[work.resource] = key
            starts[key] = duration
            self.emit("start", work, duration_us=duration)
        # A canceled producer cannot satisfy an edge. Propagate to a fixed point.
        while blocked := sorted(k for k in self.waiting
                                if not self.canceled.isdisjoint(jobs[k].deps)):
            for key in blocked:
                self.waiting.remove(key)
                self.canceled.add(key)
                self.emit("cancel", jobs[key], reason="dependency_canceled")
        # Change actual SimPy registration without changing queue arbitration.
        for key in self.plan.registration:
            if key in starts:
                self.env.process(self.execute(key, starts[key]))

    def settle(self):
        batch = [self.plan.jobs[k] for k in sorted(self.finished)]
        self.finished.clear()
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
        for work in batch:
            if work.stage == "D":
                self.requests[work.members[0]].publish(work, self.emit)

    def run(self):
        self.initialize()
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
        if self.waiting or self.ready or self.completed | self.canceled != self.plan.jobs.keys():
            raise RuntimeError("deadlock or unsatisfied dependency")
        return self.events
