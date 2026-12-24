"""Describe the actual V work in the frozen hand calculations."""

from .integrity import one
from .population import record, mapping
from pathlib import Path
import sys

EXAMPLES = ("8561", "8761", "8526", "7488")


def examples(out):
    with (out / "examples.tsv").open("x") as fp:
        print(
            "code",
            "rule",
            "step",
            "members",
            "input",
            "selected",
            "S",
            "band",
            "V",
            "committed",
            "key",
            sep="\t",
            file=fp,
        )
        for f in EXAMPLES:
            for rule in ("IT", "L"):
                x = record(one(out / "raw" / f"{f}-{rule}.gz"), mapping(f))
                for j, r in enumerate(x["rounds"], 1):
                    print(
                        f,
                        rule,
                        j,
                        *(
                            r[k]
                            for k in (
                                "members",
                                "length",
                                "chosen",
                                "width",
                                "band",
                                "ticks",
                                "commit",
                                "key",
                            )
                        ),
                        sep="\t",
                        file=fp,
                    )


if __name__ == "__main__":
    examples(Path(sys.argv[1]))
