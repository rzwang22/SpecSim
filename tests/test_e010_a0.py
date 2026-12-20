from functools import cache
import json
from pathlib import Path

import pytest

from experiments.E009 import bounds
from experiments.E009.archive import transfer

KEY = "wave-5-8-12-base-efficiency-B9@split"


@pytest.fixture(scope="module")
def proof(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("links")
    src = Path("results/E009")
    raw = tmp / "raw"
    transfer(src, raw, True)
    rows = [json.loads(line) for line in (src / "anchors.jsonl").read_bytes().splitlines()]
    idx = next(i for i, v in enumerate(rows) if v["case_id"] == KEY)
    # Only the immutable, separately verified input is shared between anchor mutations.
    with pytest.MonkeyPatch.context() as patch:
        if hasattr(bounds, "checked_index"):
            patch.setattr(bounds, "checked_index", cache(bounds.checked_index))

        def verify(field=None, value=None):
            copy = list(rows)
            if field == "alternative":
                copy = [
                    dict(r, path=[4, 1, 8])
                    if r["flow"] == "wave-5-8-12" and r["policy"] != "ar_single"
                    else r
                    for r in copy
                ]
            elif field == "missing":
                copy.pop(idx)
            elif field == "duplicate":
                copy.append(copy[idx])
            elif field:
                copy[idx] = dict(copy[idx], **{field: value})
            (tmp / "anchors.jsonl").write_text("".join(json.dumps(r) + "\n" for r in copy))
            bounds.check(raw, tmp)

        yield verify


@pytest.mark.parametrize(
    "field,value",
    [
        ("actions", [5, 1, 8]),
        ("actions", [1, 4, 8]),
        ("events", 171),
        ("registrations", 5),
        ("m", 8),
        ("B", 8),
        ("cap", 2),
        ("actions", [4, True, 8]),
        ("first", [True, 4]),
        ("events", 170.0),
        ("gap_us", False),
        ("role", "AR"),
        ("decisions", 3.0),
        ("group", "c1"),
        ("missing", None),
        ("duplicate", None),
    ],
)
def test_link(proof, field, value):
    with pytest.raises(ValueError, match=KEY + r".*expected.*observed"):
        proof(field, value)


@pytest.mark.parametrize("field,value", [("path", [5, 1, 8]), ("gap_us", 1)])
def test_bad_bound(proof, field, value):
    with pytest.raises(ValueError):
        proof(field, value)


def test_distinct_optimal_paths(proof):
    proof()
    proof("alternative")
