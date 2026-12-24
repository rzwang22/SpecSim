"""Public reader for manually supplied price streams. Frozen reducers receive replayable sequences."""

from .analysis import primary
from .audit import estimates, text
from .integrity import ROOT, exact, same


def pooled(source):
    # Establish the finite input once. primary verifies the entire ordered identity space.
    rows = tuple(source)
    result = primary(rows)
    ref = estimates(rows)["main"]
    same(text(result), {k: ref[k] for k in result}, "primary vs independent")
    return result


if __name__ == "__main__":
    print(text(pooled(exact(ROOT / "prices.gz", 5888))))
