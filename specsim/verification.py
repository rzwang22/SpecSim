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


EOS = "␃"  # One reserved code point (U+2403), counted like any other token.


class GreedyVerifier:
    """Read a target position only when a just-finished call requires it."""

    def __init__(self, target, limit, *, bonus=True):
        if not isinstance(target, str):
            raise ValueError("expected a target string")
        self._target = target
        self._limit = limit
        self._bonus = bonus

    def __call__(self, rid, prefix, selected):
        matched = []
        cursor = len(prefix)
        for path in selected:
            if path[:-1] != (matched[-1] if matched else prefix):
                raise ValueError("non-contiguous draft chain")
            token = self._target[cursor:cursor + 1]
            if not token:
                return Verdict(tuple(matched), "", "target_uncovered")
            if path[-1] != token:
                return Verdict(tuple(matched), token, "correction")
            matched.append(path)
            cursor += 1
            if token == EOS or cursor == self._limit:
                return Verdict(tuple(matched), "", "accepted")

        if matched and not self._bonus:
            return Verdict(tuple(matched), "", "accepted")

        # An empty chain is one AR step. A full nonempty chain earns one bonus.
        token = self._target[cursor:cursor + 1]
        if not token:
            return Verdict(tuple(matched), "", "target_uncovered")
        return Verdict(tuple(matched), token, "bonus" if matched else "ar")


class TreeVerifier:
    """Only descend through selected children, reading one private position at a time."""

    def __init__(self, target, limit):
        if not isinstance(target, str):
            raise ValueError("expected a target string")
        self._target = target
        self._limit = limit

    def __call__(self, rid, prefix, selected, record):
        children = {}
        for path in selected:
            children.setdefault(path[:-1], set()).add(path)
        matched = []
        while len(prefix) < self._limit and not prefix.endswith(EOS):
            pos = len(prefix)
            token = self._target[pos:pos + 1]
            record(pos, token)
            if not token:
                return Verdict(tuple(matched), "", "target_uncovered")
            if prefix not in children:
                return Verdict(tuple(matched), token, "bonus" if matched else "ar")
            if prefix + token not in children[prefix]:
                return Verdict(tuple(matched), token, "correction")
            prefix += token
            matched.append(prefix)
        return Verdict(tuple(matched), "", "accepted")
