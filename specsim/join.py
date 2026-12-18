"""Data readiness for a forward that also consumes a concurrent chain's head."""

from dataclasses import dataclass

from .policy import Work


@dataclass
class ChainJoin:
    forward: Work
    parent: str
    forward_ready: bool = False
    chain_ready: bool = False
    head: Work | None = None
    count: int = 0
    missing: bool = False

    def receive(self, draft, result):
        if (self.chain_ready or draft.members != self.forward.members
                or draft.parent != self.parent):
            raise ValueError("inconsistent join producer")
        if result is None:
            self.missing = self.chain_ready = True
            return
        if not self.count:
            self.head = result
        self.count += 1
        self.parent += result.token
        self.chain_ready = (self.count == self.forward.join_steps
                            or result.token == self.forward.stop_token)
