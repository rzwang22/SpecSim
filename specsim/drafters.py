"""Deterministic proposal sources. Factories receive only draft-side data."""

from .decode import DraftTable
from .modulo import modulo
from .proposals import DraftResult, paths_result
from .verification import EOS


def step(table):
    read = DraftTable(table)

    def propose(s):
        token = read(s.parent, 0)
        if token is None:
            return DraftResult("draft_uncovered")
        path = s.parent + token
        more = token != EOS and len(path) - len(s.prefix) < s.depth
        return paths_result(s, (path,), more=more)

    return propose


def chain(snapshot, text):
    paths = []
    path = snapshot.parent
    for token in text:
        path += token
        paths.append(path)
        if token == EOS:
            break
    return paths_result(snapshot, paths)


def block(table):
    def propose(s):
        text = table.get(s.prefix, "")
        if not isinstance(text, str):
            raise ValueError("expected block string")
        if len(text) < s.depth and EOS not in text:
            return DraftResult("draft_uncovered", provided=len(text))
        return chain(s, text[:s.depth])

    return propose


def ngram(table):
    def propose(s):
        history = s.prompt + s.prefix
        # The occurrence must end at least one character before the query.
        if len(history) < 5:
            return DraftResult("miss")
        start = history.rfind(history[-2:], 0, len(history) - 3)
        if start < 0:
            return DraftResult("miss")
        end = min(len(history) - 2, start + 2 + min(3, s.depth))
        return chain(s, history[start + 2:end])

    return propose


def tree(table):
    def propose(s):
        if s.prefix not in table:
            return DraftResult("draft_uncovered")
        paths = table[s.prefix]
        if not isinstance(paths, (list, tuple)):
            raise ValueError("expected absolute candidate paths")
        return paths_result(s, paths)

    return propose


FACTORIES = {"ar": lambda table: None, "step": step, "block": block, "ngram": ngram, "tree": tree}
FACTORIES["modulo"] = modulo
