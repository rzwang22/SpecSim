"""Cross-check the engine output against the integer-input oracle, without archive answers."""

import pytest
from experiments.E023.integrity import one, digest
from test_e025_engine import b_matrix  # noqa: F401 — share one generated matrix


def test_integer_matrix(request):
    from experiments.E025 import reference

    reference.verify(request.getfixturevalue("b_matrix"))


def test_reference_hand():
    from experiments.E025 import reference

    model = reference.predict("1111", "L", "K0")
    first, second, *rest = reference.workload("1111", "L", model)
    # Two contexts of length 6/7 and one child each, retaining 6+8 rows.
    assert first["peak"] == 2 * 8 + 14
    assert first["shape"]["visible_k"] == 21 + 7 + 28 + 8
    assert first["cat"] == first["read"] == 0
    assert second["shape"]["visible_k"] == 7 + 9 + 2 * 10
    assert second["shape"]["visible_u"] == 28 + 45 + 2 * 10
    assert second["shape"]["rect_k"] == 2 * 3 * (8 + 3)
    assert second["cat"] == 2 * (8 + 3)
    assert rest[7]["write"] == 1 + 8
    assert rest[7]["shape"]["rect_k"] == 270
    assert rest[7]["second"] == 1


@pytest.mark.parametrize(
    "issue",
    [
        "valid",
        "sibling",
        "wrong_candidate",
        "cross_owner",
        "anonymous",
        "age",
        "work",
        "no_discard",
        "second_child",
        "release",
        "repeat",
        "timing",
        "billing",
        "late",
        "boolean",
        "extra",
        "omit_first",
        "registration",
    ],
)
def test_source_corruption(request, issue):
    from experiments.E025 import reference

    case = "1111-L-K0"
    raw = one(request.getfixturevalue("b_matrix") / "raw" / f"{case}.gz")
    es = raw["events"]
    tick = [e for e in es if e["step"] == 10]
    start = next(e for e in tick if e["event"] == "start" and e["stage"] == "V")
    commit = next(e for e in tick if e["event"] == "commit" and e["request_id"] == "1111D")
    snap = start["kv"]
    row = snap["rows"][1]
    if issue == "sibling":
        a, b = [e for e in tick if e["event"] == "pending" and e["request_id"] == "1111D"]
        i, j = a["seq"] - 1, b["seq"] - 1
        es[i], es[j] = dict(b, seq=i + 1), dict(a, seq=j + 1)
    elif issue == "wrong_candidate":
        row["paths"][-1][0] += 1
    elif issue == "cross_owner":
        row["owner"] = "1111B"
    elif issue == "anonymous":
        snap["key"] = "0" * 64
    elif issue == "age":
        row["version"] += 1
    elif issue == "work":
        row["work"] = "9.A.V"
    elif issue == "no_discard":
        commit["kv"]["drop"] = []
    elif issue == "second_child":
        k = commit["kv"]
        k["keep"][-1], k["drop"][0] = k["drop"][0], k["keep"][-1]
    elif issue == "release":
        next(e for e in es if e["event"] == "stop")["kv"]["release"] += 1
    elif issue == "repeat":
        es.insert(commit["seq"], commit)
    elif issue == "timing":
        commit["t_us"] -= 1
    elif issue == "billing":
        start["charged"] += 1
        start["duration_us"] += 1
    elif issue == "late":
        next(e for e in es if e["event"] == "arrival")["t_us"] += 1
    elif issue == "boolean":
        row["c"] = False
    elif issue == "extra":
        snap["shape"]["extra"] = 0
    elif issue == "omit_first":
        raw["events"] = [e for e in es if e["step"] != 1]
    elif issue == "registration":
        raw["registrations"][0]["t_us"] += 1
    if issue in {"wrong_candidate", "cross_owner", "age", "work", "boolean"}:
        snap["key"] = digest(["K", snap["rows"]])  # self-consistent, still wrong
    if issue in {"valid", "sibling"}:
        reference.inspect("1111", "L", "K0", raw)
    else:
        with pytest.raises(ValueError):
            reference.inspect("1111", "L", "K0", raw)
