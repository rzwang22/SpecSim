"""A synthetic source whose output shape depends on committed length."""

from .proposals import paths_result


def modulo(table):
    def propose(snapshot):
        root = snapshot.prefix
        text = ("a", "bc", "")[len(root) % 3][:snapshot.depth]
        return paths_result(snapshot, (root + text[:i] for i in range(1, len(text) + 1)))

    return propose
