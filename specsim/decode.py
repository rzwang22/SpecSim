"""Public, one-decision-at-a-time serial policy and separate draft source."""

from dataclasses import dataclass

from .policy import Observation, Stop, Work
from .verification import EOS


class DraftTable:
    def __init__(self, table):
        if not isinstance(table, dict):
            raise ValueError("expected a prefix-to-draft table")
        self._table = table

    def __call__(self, prefix, offset):
        # Only the requested entry is inspected, once at each D completion.
        proposal = self._table.get(prefix, "")
        if not isinstance(proposal, str):
            raise ValueError("expected a draft string")
        return proposal[offset:offset + 1] or None


@dataclass(frozen=True)
class SerialPolicy:
    k: int

    def __call__(self, view: Observation) -> Work | Stop:
        if view.outcome in ("target_uncovered", "draft_uncovered"):
            return Stop(view.outcome)
        if view.prefix.endswith(EOS):
            return Stop("eos")
        if view.remaining == 0:
            return Stop("limit")

        batch = f"r{view.round_id}"
        deps = () if view.previous_id is None else (view.previous_id,)
        members = (view.request_id,)
        paths = view.candidates
        parent = paths[-1] if paths else view.prefix
        if len(paths) < min(self.k, view.remaining) and not parent.endswith(EOS):
            return Work(f"{batch}.D{len(paths) + 1}", "D", batch, members, deps,
                        "device", parent=parent, round_id=view.round_id)
        return Work(f"{batch}.V", "V", batch, members, deps, "device",
                    round_id=view.round_id, verify_paths=paths)
