"""Only the completion-time verifier has access to private target strings."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Verdict:
    accepted: tuple[str, ...]  # absolute paths of matched, selected nodes
    extra: str                 # one target token, or empty at exhaustion
    reason: str


class TargetVerifier:
    def __init__(self, targets, requests, *, single_position):
        if (not isinstance(targets, dict) or set(targets) != set(requests)
                or any(not isinstance(t, str) for t in targets.values())):
            raise ValueError("expected one target string per request")
        if single_position and any(not t for t in targets.values()):
            raise ValueError("a single-position check requires a target token")
        self._targets = dict(targets)
        self._single = single_position

    def __call__(self, rid, prefix, selected):
        stream = self._targets[rid]
        if not stream.startswith(prefix):
            raise ValueError("committed prefix conflicts with verifier input")
        if self._single:
            if len(prefix) == len(stream):
                raise ValueError(f"target replay exhausted for {rid}")
            stream = stream[:len(prefix) + 1]
        matched = []
        for i in range(len(prefix), len(stream)):
            path = stream[:i + 1]
            if path not in selected:
                has_child = any(p[:-1] == path[:-1] for p in selected)
                return Verdict(tuple(matched), stream[i], "correction" if has_child else "leaf")
            matched.append(path)
        return Verdict(tuple(matched), "", "matched" if self._single else "exhausted")
