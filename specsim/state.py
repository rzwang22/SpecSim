"""Request-local settlement. Paths are relative to the prefilled context."""

from dataclasses import dataclass, field

from .policy import Work


@dataclass
class Request:
    rid: str
    prefix: str = ""
    prefix_producer: str | None = None
    # Path -> producing draft ID. Initial candidates have no producer.
    pending: dict[str, str | None] = field(default_factory=dict)
    retired: dict[str, str | None] = field(default_factory=dict)
    # Keep published drafts while their speculative ancestors are unresolved.
    drafts: dict[str, Work] = field(default_factory=dict)
    invalid: dict[str, str] = field(default_factory=dict)

    def begin(self, work):
        if work.parent != self.prefix and work.parent not in self.pending:
            raise ValueError(f"{work.id} has no live parent")
        self.drafts[work.id] = work

    def lose_output(self, work, *, started=True):
        """Record even a never-published output, without erasing a live path."""
        path = work.parent + work.token
        if path != self.prefix and path not in self.pending:
            if started:
                self.retired[path] = work.id
            else:
                self.retired.setdefault(path, work.id)

    def publish(self, work, emit):
        path = work.parent + work.token
        if work.id in self.invalid:
            self.lose_output(work)
            emit("discard", work, path=path, reason=self.invalid[work.id])
        elif not path.startswith(self.prefix) or len(path) <= len(self.prefix):
            self.lose_output(work)
            emit("discard", work, path=path, reason="position_already_resolved")
        else:
            if path in self.pending:
                raise ValueError(f"duplicate draft {path}")
            self.pending[path] = work.id
            emit("pending", work, path=path, reason="draft_complete")

    def settle(self, work, verdict, emit):
        """Extend by accepted edges and at most one target-only token."""
        old = self.prefix
        context = dict(request_id=self.rid, branch_id=old)
        emit("verdict", work, **context, matched=list(verdict.accepted),
             extra=verdict.extra, reason=verdict.reason)
        for path in verdict.accepted:
            if path not in self.pending or path[:-1] != self.prefix:
                raise ValueError(f"invalid accepted edge {path}")
            self.prefix = path
            emit("accept", work, **context, path=path, token=path[-1])
        self.prefix += verdict.extra
        if self.prefix == old:
            return
        emit("commit", work, **context, tokens=list(self.prefix[len(old):]),
             prefix=self.prefix, reason=verdict.reason)
        self.retired[old] = self.prefix_producer
        self.prefix_producer = self.pending.get(self.prefix) if not verdict.extra else None
        for path in sorted(self.pending):
            if path.startswith(self.prefix) and len(path) > len(self.prefix):
                continue
            producer = self.pending.pop(path)
            if path != self.prefix:
                self.retired[path] = producer
            reason = "resolved" if self.prefix.startswith(path) else "prefix_conflict"
            emit("retire", work, **context, path=path, reason=reason)
        for key, draft in sorted(self.drafts.items()):
            # Invalidate by the *input* branch. A directly rejected proposal
            # was still computed from a valid input and is accounted separately.
            if self.prefix.startswith(draft.parent):
                del self.drafts[key]
            elif not draft.parent.startswith(self.prefix):
                del self.drafts[key]
                self.invalid[key] = "ancestor_rejected"
                emit("invalidate_work", draft, reason=self.invalid[key], trigger=work.id,
                     prefix=self.prefix)
