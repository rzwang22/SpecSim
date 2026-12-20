"""One event loop for all work graphs. SimPy owns the only clock."""

from dataclasses import replace
from math import inf

import simpy

from .join import ChainJoin
from .policy import Observation, Plan, Stop, priority
from .state import Request


class Signals:
    """Timed external inputs. Reverse registration also crosses a device timeout.

    Normally enqueue the full calendar. In reverse mode enqueue only the next
    idle wake or the inputs inside an already dispatched physical interval.
    Neither mode gives the controller the calendar or a lookahead interval.
    """
    def __init__(self, env, records, reverse):
        self.env = env
        self.calendar = sorted(records, key=lambda r: (-r[0], r[1] if reverse else -r[1]))
        self.pending = len(records)
        self.inbox = []
        if not reverse:
            self.through(inf)

    def through(self, time):
        while self.calendar and self.calendar[-1][0] <= time:
            at, rank, data = self.calendar.pop()
            timer = self.env.timeout(at - self.env.now, (rank, data))
            timer.callbacks.append(self.inbox.append)

    def wake(self):
        if not self.inbox and self.pending == len(self.calendar) and self.pending:
            self.through(self.calendar[-1][0])

    def receive(self):
        self.pending -= len(self.inbox)
        batch = sorted((timer.value for timer in self.inbox), key=lambda v: v[0])
        self.inbox.clear()
        return batch


class Engine:
    def __init__(self, case_id, plan: Plan, latency, verifier, events, *,
                 policy=None, draft_provider=None, limit=None,
                 audit=False, reverse=False, by_parent=False, pool=None, controller=None, notifications=None):
        if controller is not None and (policy is not None or plan.jobs or pool is not None or audit):
            raise ValueError("controller requires an empty dynamic plan")
        self.controller = controller
        self.env = simpy.Environment()
        self.signals = Signals(self.env, notifications, reverse) if notifications is not None else None
        self.case_id = case_id
        self.plan = plan
        self.jobs = dict(plan.jobs)
        self.policy = policy
        self.draft_provider = draft_provider
        self.limit = limit
        self.stopped = False
        self.audit = audit
        self.reverse = reverse
        self.by_parent = by_parent
        self.pool = pool
        if pool is not None and (policy is None or audit or by_parent):
            raise ValueError("expected serial candidate-pool protocol")
        self.round_id = 1
        self.joins = {}  # batch -> forward/chain barrier, no resource held
        self.queries = {}  # immutable (key, offset) independent of branch retirement
        if policy is not None and (self.jobs or len(plan.requests) != 1):
            raise ValueError("dynamic policy requires an empty single-request plan")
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
        self.queued_inputs = {}  # dynamic V -> root, immutable path/source pairs
        self.snapshots = {}  # verifier input frozen at dispatch

    def emit(self, event, work=None, *, request_id=None, branch_id=None, **details):
        if self.policy is not None:
            details["round_id"] = work.round_id if work else None
        if self.audit and work:
            details["mode"] = work.mode
        members = list(work.members) if work else [request_id]
        if self.controller is not None:
            details["step"] = work.round_id if work else self.controller.step
            if not work and request_id is None:
                members = []
        if len(members) == 1:
            request_id = members[0]
        if work and work.stage == "D" and self.controller is None:
            branch_id = work.parent
        if self.pool is not None and event in ("accept", "retire"):
            node = self.pool.live[details["path"]]
            details.update(node_id=node.node_id, producer=node.producer)
        self.events.append(dict(
            case_id=self.case_id, seq=len(self.events) + 1, t_us=self.env.now,
            event=event, work_id=work.id if work else None, request_id=request_id,
            members=members, batch_id=work.batch if work else None,
            stage=work.stage if work else None, resource=work.resource if work else None,
            deps=list(work.deps) if work else [], branch_id=branch_id, **details))

    def submit(self, work):
        """Enroll a frozen batch in the existing dependency and resource queues."""
        if (work.id in self.jobs or not work.members or len(set(work.members)) != len(work.members)
                or not self.requests.keys() >= set(work.members)
                or not self.completed.issuperset(work.deps)):
            raise ValueError("invalid batch work or dependency")
        self.jobs[work.id] = work
        self.waiting.add(work.id)
        self.emit("create", work)

    def initialize(self):
        if self.controller is not None:
            self.controller.initialize(self)
            return
        for rid, state in self.requests.items():
            info = self.pool.settings if self.pool is not None else {}
            self.emit("request", request_id=rid, branch_id="", prefix="", **info)
            if self.pool is not None:
                self.pool.seed(state, self.plan.initial[rid], self.emit)
                continue
            initial = self.plan.initial[rid]
            if self.policy is not None and (
                    any(not isinstance(p, str) or not p or (p[:-1] and p[:-1] not in initial)
                        for p in initial) or len(set(initial)) != len(initial)):
                raise ValueError("invalid initial candidates")
            for path in initial:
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

    def retire_pending(self, state, trigger, reason="request_stopped"):
        for path in sorted(state.pending):
            state.retired[path] = state.pending.pop(path)
            self.emit("retire", trigger, request_id=state.rid, path=path, reason=reason)
        state.drafts.clear()
        if self.pool is not None:
            # No consumers survive a serial round. A retired descendant
            # can later become the committed root through AR or a bonus.
            self.pool.live.clear()
            state.retired.clear()

    def retire_joins(self, rid):
        """End logical waits. In-flight inputs still belong to their devices."""
        for batch, join in list(self.joins.items()):
            forward = join.forward
            if rid not in forward.members:
                continue
            del self.joins[batch]
            if join.forward_ready:
                # Already released: no later completion can discard this result.
                del self.snapshots[forward.id]
                self.emit("discard", forward, reason="request_stopped")

    def resume(self, settled=()):
        """One decision per settlement, including all results and outstanding IDs."""
        if self.policy is None or self.stopped:
            return
        # Resolve losses in the existing queue before exposing it. Dispatch
        # will arbitrate surviving work together with the new actions.
        if self.waiting or self.ready:
            self.update_ready()
        rid, = self.plan.requests
        state = self.requests[rid]
        # Preserve the serial interface for singleton completions.
        prior, outcome = settled[0] if len(settled) == 1 else (None, None)
        active = tuple(sorted(self.occupied.values())) + tuple(sorted(self.waiting | self.ready.keys()))
        view = Observation(self.env.now, rid, state.prefix, tuple(state.pending),
                           self.limit - len(state.prefix), self.round_id,
                           prior, outcome, settled, active,
                           tuple(self.pool.live.values()) if self.pool is not None else ())
        actions = self.policy(view)
        if isinstance(actions, Stop):
            self.retire_joins(rid)
            self.retire_pending(state, self.jobs.get(prior))
            self.stopped = True
            self.emit("stop", request_id=rid, prefix=state.prefix, reason=actions.reason)
            return
        if self.pool is not None and (isinstance(actions, tuple) or actions.join_steps
                                      or actions.verify_paths is not None or active):
            raise ValueError("candidate pool requires one serial action")
        for action in actions if isinstance(actions, tuple) else (actions,):
            if (action.id in self.jobs or not self.completed.issuperset(action.deps)
                    or action.members != (rid,) or action.round_id != self.round_id
                    or action.stage not in ("D", "V")):
                raise ValueError("invalid dynamic work or dependency")
            if self.pool is not None and action.stage == "V":
                self.pool.selection(state, action)
            elif action.selected is not None:
                raise ValueError("node selection requires a candidate pool")
            if action.stage == "V" and action.verify_paths is not None:
                paths = tuple(action.verify_paths)
                if any(not isinstance(path, str) or not path
                       or path not in state.pending or path[:-1] != parent
                       for parent, path in zip((state.prefix, *paths), paths)):
                    raise ValueError("stale verification inputs")
                self.queued_inputs[action.id] = (
                    state.prefix, tuple((p, state.pending[p]) for p in paths))
            self.jobs[action.id] = action
            self.waiting.add(action.id)
            self.emit("create", action, prefix=view.prefix, remaining=view.remaining,
                      candidates=list(view.candidates))

    def execute(self, key, duration):
        if self.controller is not None:
            self.controller.register(self.env.now, self.jobs[key])
        timer = self.env.timeout(duration)
        if self.signals:
            self.signals.through(self.env.now + duration)
        yield timer
        self.finished.append(key)
        return key

    def snapshot(self, work):
        inputs = {}
        for rid in work.members:
            state = self.requests[rid]
            bindings = self.plan.consumes.get(work.id, {})
            if self.pool is not None:
                paths = self.pool.selection(state, work)
                self.emit("select", work, root=state.prefix, budget=self.pool.settings["budget"],
                          selected=list(work.selected), rows=1 + len(paths))
            elif work.id in self.queued_inputs:
                _, bound = self.queued_inputs.pop(work.id)
                paths = tuple(p for p, _ in bound)
            elif work.verify_paths is not None:
                paths = work.verify_paths
                if any(not isinstance(path, str) or not path
                       or path not in state.pending or path[:-1] != parent
                       for parent, path in zip((state.prefix, *paths), paths)):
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
            inputs[rid] = (state.prefix, paths, tuple(state.pending[p] for p in paths))
        self.snapshots[work.id] = inputs
        if work.join_steps:
            if len(inputs) != 1 or work.batch in self.joins or work.join_steps < 0:
                raise ValueError("expected one forward per joined chain")
            self.joins[work.batch] = ChainJoin(work, paths[-1] if paths else state.prefix)

    def lost_input(self, work):
        """Identify a known loss, leaving unknown or malformed inputs as errors."""
        if work.stage == "D":
            rid = work.members[0]
            state = self.requests[rid]
            if work.parent in state.retired:
                return rid, work.parent, state.retired[work.parent], "parent_retired"
        else:
            if work.id in self.queued_inputs:
                rid, = work.members
                state = self.requests[rid]
                root, bound = self.queued_inputs[work.id]
                for path, producer in bound:
                    if (state.prefix != root or path not in state.pending
                            or state.pending[path] != producer):
                        return rid, path, producer, "draft_unavailable"
                if state.prefix != root:  # an empty AR input still binds its root
                    return rid, root, None, "draft_unavailable"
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
                if self.stopped:
                    del self.ready[key]
                    self.queued_inputs.pop(key, None)
                    self.canceled.add(key)
                    self.emit("cancel", work, reason="request_stopped")
                    changed = True
                    continue
                lost = self.lost_input(work)
                if lost is None:
                    continue
                rid, path, producer, reason = lost
                if producer in self.canceled:
                    reason = "dependency_canceled"
                if work.stage == "D" and work.token:
                    self.requests[rid].lose_output(work, started=False)
                del self.ready[key]
                self.queued_inputs.pop(key, None)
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
            if self.controller is not None:
                info = self.controller.start(work)
            elif work.stage == "V":
                self.snapshot(work)
            else:
                state = self.requests[work.members[0]]
                if self.pool is not None:
                    self.queries[key] = self.pool.snapshot(state, work)
                else:
                    state.begin(work)
                if self.pool is None and self.draft_provider is not None:
                    base = work.parent if self.by_parent else state.prefix
                    self.queries[key] = (base, len(work.parent) - len(base))
            duration = self.latency(work)
            if type(duration) is not int or duration <= 0:
                raise ValueError("expected a positive integer duration in microseconds")
            del self.ready[key]
            self.occupied[work.resource] = key
            starts[key] = duration
            audit = {}
            for rid, producer in self.plan.consumes.get(work.id, {}).items():
                prefix, paths, _ = self.snapshots[key][rid]
                if sum(p[:-1] == prefix for p in self.requests[rid].pending) > 1:
                    audit[rid] = dict(producer=producer, path=paths[0])
            if self.controller is None:
                info = {"inputs": audit} if audit else {}
            if self.pool is not None:
                if work.stage == "D":
                    info["snapshot"] = self.queries[key].record()
                else:
                    prefix, paths, _ = self.snapshots[key][work.members[0]]
                    info.update(prefix=prefix, paths=list(paths), selected=list(work.selected))
            if self.audit:
                if work.stage == "D":
                    info["query_key"], info["offset"] = self.queries[key]
                else:
                    rid, = work.members
                    prefix, paths, _ = self.snapshots[key][rid]
                    info.update(prefix=prefix, context=paths[-1] if paths else prefix,
                                prefix_producer=self.requests[rid].prefix_producer,
                                bindings=self.bindings(rid, paths), join_steps=work.join_steps)
            self.emit("start", work, duration_us=duration, **info)
        # Change actual SimPy registration without changing queue arbitration.
        order = self.plan.registration or tuple(starts)
        for key in reversed(order) if self.reverse else order:
            if key in starts:
                self.env.process(self.execute(key, starts[key]))

    def bindings(self, rid, paths):
        return [dict(path=p, producer=self.requests[rid].pending[p]) for p in paths]

    def verify(self, work, head=None):
        for rid, (prefix, paths, producers) in self.snapshots.pop(work.id).items():
            state = self.requests[rid]
            if state.prefix != prefix:
                raise ValueError("overlapping verification of a stale prefix")
            if any(p not in state.pending or state.pending[p] != source
                   for p, source in zip(paths, producers, strict=True)):
                raise ValueError("stale verification producer")
            if head is not None:
                # An earlier chain head is already published. A same-tick one
                # can be compared privately, without calling the policy.
                path = head.parent + head.token
                if path not in state.pending:
                    if head.id not in self.completed or head.id in state.invalid:
                        raise ValueError("unavailable comparison input")
                    state.pending[path] = head.id
                    self.emit("staged", head, path=path, reason="private_comparison")
                if state.pending[path] != head.id:
                    raise ValueError("stale comparison producer")
                paths += (path,)
            if self.pool is not None:
                if self.pool.selection(state, work) != paths:
                    raise ValueError("stale selected identities")

                def record(offset, token):
                    self.emit("target_read", work, offset=offset, token=token)

                verdict = self.verifier(rid, prefix, paths, record)
            else:
                verdict = self.verifier(rid, prefix, paths)
            if self.audit:
                count = len(verdict.accepted) + (verdict.reason == "correction")
                self.emit("compare", work, bindings=self.bindings(rid, paths[:count]))
            state.settle(work, verdict, self.emit)
            if self.pool is not None:
                self.retire_pending(state, work, "round_closed")
            if self.policy is not None and state.prefix == prefix and verdict.reason != "target_uncovered":
                raise ValueError("verification made no progress")
        self.round_id += 1
        return verdict.reason

    def read_draft(self, work):
        if self.pool is not None:
            return self.draft_provider(self.queries[work.id])
        if self.draft_provider is None:
            return work
        base, offset = self.queries.pop(work.id)
        token = self.draft_provider(base, offset)
        if token is not None and (not isinstance(token, str) or len(token) != 1):
            raise ValueError("draft must be one token")
        if self.audit:
            self.emit("result", work, query_key=base, offset=offset,
                      path=work.parent + token if token else None, reason="snapshot")
        if token is None:
            return None
        result = replace(work, token=token)
        self.jobs[work.id] = result
        return result

    def publish(self, work, result):
        state = self.requests[work.members[0]]
        if self.pool is not None:
            return self.pool.publish(state, work, self.queries.pop(work.id), result, self.emit)
        if self.stopped or work.id in state.invalid:
            reason = state.invalid.get(work.id, "request_stopped")
            if result is not None:
                state.lose_output(result)
            self.emit("discard", work, path=result.parent + result.token if result else None,
                      reason=reason)
            return "discard"
        if result is None:
            state.drafts.pop(work.id, None)
            return "draft_uncovered"
        # A compatible parent may itself have been committed in the meantime.
        if work.id in state.drafts:
            state.drafts[work.id] = result
        state.publish(result, self.emit)
        return None

    def settle(self):
        batch = [self.jobs[k] for k in sorted(self.finished)]
        self.finished.clear()
        for work in batch:
            self.emit("complete", work)
            del self.occupied[work.resource]
            self.emit("release", work)
            self.completed.add(work.id)

        if self.controller is not None:
            self.controller.complete(batch)
            return
        outcomes, drafts, decisions = {}, {}, []
        for work in batch:
            if work.stage == "D":
                result = drafts[work.id] = self.read_draft(work)
                if work.batch in self.joins:
                    self.joins[work.batch].receive(work, result)
                continue
            if self.audit:
                self.emit("result", work, reason="forward_ready")
            if self.stopped:
                del self.snapshots[work.id]
                self.emit("discard", work, reason="request_stopped")
            elif work.join_steps:
                self.joins[work.batch].forward_ready = True
                outcomes[work.id] = "forward_ready"
            else:
                decisions.append((work, None))

        for key, join in list(self.joins.items()):
            if not (join.forward_ready and join.chain_ready):
                continue
            del self.joins[key]
            work = join.forward
            if join.missing:
                del self.snapshots[work.id]
                self.emit("discard", work, reason="draft_uncovered")
                outcomes[work.id] = "draft_uncovered"
            else:
                decisions.append((work, join.head))

        for work, head in decisions:
            if head and head.id in drafts:
                # The comparison itself consumes the privately staged result.
                del drafts[head.id]
                outcomes[head.id] = "staged"
            outcomes[work.id] = self.verify(work, head)

        # A missing target ends the replay. A simultaneous private result
        # cannot become a new visible candidate on the way to Stop.
        gap = "target_uncovered" in outcomes.values()
        for key, result in drafts.items():
            work = self.jobs[key]
            if gap and result is not None:
                self.emit("discard", work, path=result.parent + result.token,
                          reason="target_uncovered")
                outcomes[key] = "discard"
                continue
            reason = self.publish(work, result)
            if reason == "draft_uncovered" and work.batch in self.joins:
                reason = "waiting_for_forward"
            outcomes[key] = reason
        if self.policy is not None:
            for key, reason in outcomes.items():
                if reason in ("target_uncovered", "draft_uncovered"):
                    self.retire_pending(self.requests[self.plan.requests[0]], self.jobs[key])
                    break
        if self.audit:
            for work, _ in decisions:
                if outcomes[work.id] != "target_uncovered":
                    for path, producer in self.requests[work.members[0]].pending.items():
                        self.emit("retain", work, path=path, producer=producer)
        self.resume(tuple(sorted(outcomes.items())))

    def run(self):
        self.initialize()
        self.resume()
        self.dispatch()
        signals = self.signals
        if signals and not signals.pending:
            self.controller.notify((), True)
        while self.occupied or (signals and signals.pending and not self.stopped):
            if signals and not self.occupied:
                signals.wake()
            if self.env.peek() == inf:
                raise RuntimeError("active work without a completion event")
            self.env.step()
            # Include all process initializations, timeouts and returns at now.
            while self.env.peek() == self.env.now:
                self.env.step()
            if self.finished or (signals and signals.inbox):
                if self.finished:
                    self.settle()
                if signals and not self.stopped:
                    batch = signals.receive()
                    self.controller.notify(batch, signals.pending == 0)
                self.dispatch()
        if (self.waiting or self.ready or self.joins or self.queued_inputs
                or self.snapshots or self.queries
                or self.completed | self.canceled != self.jobs.keys()):
            raise RuntimeError("deadlock or unsatisfied dependency")
        if (self.policy is not None or self.controller is not None) and not self.stopped:
            raise RuntimeError("dynamic request drained without a stop reason")
        return self.events
