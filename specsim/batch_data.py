"""Request-local draft and verification state. No clocks or scheduling decisions."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from .budget import Offer, Option, bind_scores
from .drafters import FACTORIES
from .proposals import CandidatePool
from .verification import EOS, TreeVerifier


@dataclass(frozen=True)
class Prepared:
    producer: str | None
    root: str
    ordinal: int
    ids: tuple[str, ...]
    selected: tuple[str, ...] | None = None


class Member:
    """Node IDs and draft rounds are local to this request, independent of slots."""

    def __init__(self, spec, arrival=None, *, drafting=True):
        self.rid = spec["id"]
        self.limit = spec["limit"]
        method = spec.get("method", "step")
        depth = spec.get("depth", 1)
        capacity = spec.get("capacity", 32)
        self.budget = spec.get("budget", capacity + 1)
        prompt = spec.get("prompt", "")
        if (type(self.limit) is not int or self.limit < 0 or not isinstance(prompt, str)
                or any(type(x) is not int or x < 1 for x in (depth, capacity, self.budget))
                or method not in FACTORIES or method == "ar"
                or (method == "step" and depth != 1)):
            raise ValueError("invalid member configuration")
        self.pool = CandidatePool(prompt, self.limit, depth, capacity, self.budget)
        self.arrival = arrival
        if arrival is not None:
            self.goal, self.phase_cap = spec.get("goal", 0), spec.get("phase_cap", 0)
            if any(type(v) is not int or v < 0 for v in (self.goal, self.phase_cap)):
                raise ValueError("invalid progress controls")
            self.pool.settings.update(goal=self.goal, phase_cap=self.phase_cap)
            self._scores = spec.get("scores", {})
        self._draft = FACTORIES[method](spec.get("drafts", {})) if drafting else None
        self._verify = TreeVerifier(spec["private_target"], self.limit)
        self._pending_result = None
        self.ordinal = 1
        self.prepared = None

    def draft_input(self, state, work):
        if self.prepared or state.pending:
            raise ValueError("unconsumed draft")
        return self.pool.snapshot(state, replace(work, parent=state.prefix, round_id=self.ordinal))

    def publish(self, state, work, snapshot, emit):
        result = self._draft(snapshot)
        if result.more:
            raise ValueError("expected one physical draft per member")

        def record(event, job, **fields):
            fields.update(request_id=self.rid, branch_id=snapshot.parent)
            if self.arrival is not None:
                if event == "draft_read":
                    if not isinstance(self._scores, Mapping):
                        raise ValueError("expected a score mapping by prefix")
                    pairs = self._scores.get(snapshot.prefix, ())
                    self.scores = bind_scores(snapshot.prefix, fields["nodes"], pairs)
                elif event == "pending":
                    fields["score"] = self.scores[fields["path"]]
            if event == "draft_read" and result.provided:
                fields["provided"] = result.provided
            emit(event, job, **fields)

        status = self.pool.publish(state, work, snapshot, result, record)
        if status == "draft_uncovered":
            emit("gap", work, request_id=self.rid, reason=status, confirmed=snapshot.prefix,
                 offset=len(snapshot.prefix) + result.provided)
        else:
            self.prepared = Prepared(work.id, snapshot.prefix, self.ordinal,
                                     tuple(n.node_id for n in self.pool.live.values()))
        return status

    def offer(self):
        ready = self.prepared
        options = tuple(Option(n, self.scores[n.path]) for n in self.pool.live.values())
        return Offer(self.rid, self.arrival, ready.root, self.limit - len(ready.root),
                     ready.ordinal, ready.producer, self.budget, self.goal, self.phase_cap, options)

    def bind(self, ids):
        self.prepared = replace(self.prepared, selected=tuple(ids))

    def verification_input(self, state, work, *, ar=False):
        ready = self.prepared
        if ar:
            if state.pending or ready:
                raise ValueError("AR cannot consume drafts")
            ready = Prepared(None, state.prefix, self.ordinal, (), ())
        if not ready or ready.root != state.prefix or ready.ordinal != self.ordinal:
            raise ValueError("missing or stale draft")
        ids = ready.ids if self.arrival is None else ready.selected
        bound = replace(work, selected=ids, round_id=self.ordinal)
        paths = self.pool.selection(state, bound)
        return dict(request_id=self.rid, prefix=state.prefix, remaining=self.limit - len(state.prefix),
                    producer=ready.producer, round_id=self.ordinal, selected=list(ids),
                    paths=list(paths), budget=self.budget, rows=1 + len(paths))

    def verify(self, state, work, inputs, emit):
        if inputs != self.verification_input(state, work, ar=inputs["producer"] is None):
            raise ValueError("verification binding changed")
        root = inputs["prefix"]

        def record(offset, token):
            emit("target_read", work, request_id=self.rid, branch_id=root, offset=offset, token=token)

        verdict = self._verify(self.rid, root, inputs["paths"], record)
        emit("verdict", work, request_id=self.rid, branch_id=root, matched=list(verdict.accepted),
             extra=verdict.extra, reason=verdict.reason)
        if verdict.reason == "target_uncovered":
            confirmed = verdict.accepted[-1] if verdict.accepted else root
            emit("gap", work, request_id=self.rid, reason=verdict.reason,
                 confirmed=confirmed, offset=len(confirmed))
        self.prepared = None
        self._pending_result = (work.id, verdict)

    def commit(self, state, work, emit):
        if not self._pending_result or self._pending_result[0] != work.id:
            raise ValueError("missing or mismatched verification result")
        _, verdict = self._pending_result
        self._pending_result = None

        def visible(event, job, **fields):
            if event == "verdict":  # already logged privately at V release
                return
            if event in ("accept", "retire"):
                node = self.pool.live[fields["path"]]
                fields.update(node_id=node.node_id, producer=node.producer)
                if self.arrival is not None:
                    fields["round_id"] = node.round_id
            emit(event, job, **fields)

        root = state.prefix
        state.settle(work, verdict, visible)
        for path in sorted(state.pending):
            visible("retire", work, request_id=self.rid, branch_id=root,
                    path=path, reason="round_closed")
        state.pending.clear()
        state.retired.clear()
        self.pool.live.clear()
        self.ordinal += 1
        if verdict.reason == "target_uncovered":
            return verdict.reason
        if state.prefix.endswith(EOS):
            return "eos"
        if len(state.prefix) == self.limit:
            return "limit"
