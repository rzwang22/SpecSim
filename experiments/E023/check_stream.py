"""Standalone post-freeze regression on the public price-table access boundary."""

from .integrity import ROOT, exact, check, same
from .analysis import primary


def run():
    try:
        from .reporting import pooled
    except ModuleNotFoundError as exc:
        if exc.name != "experiments.E023.reporting":
            raise
        pooled = primary
    rows = list(exact(ROOT / "prices.gz", 5888))
    reference = primary(rows)
    result = pooled(iter(rows))
    print("list G", reference["G"], "one-shot G", result["G"])
    same(str(result["G"]), str(reference["G"]), "consumed input")
    check(pooled(rows) == result == reference, "projection")
    for case in [rows[:-1], rows[184:368] + rows[184:], rows + [rows[-1]]]:
        try:
            pooled(iter(case))
        except ValueError:
            continue
        raise AssertionError("iterator identity")
    print("iterable, list, short, duplicate block, overflow verified")


if __name__ == "__main__":
    run()
