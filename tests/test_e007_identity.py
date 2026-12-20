"""Opaque physical work IDs must survive both JSON correlation and CSV projection."""
import json

import pytest

from experiments.E006.reference import check_stream
from specsim.batch_stats import replay
from specsim.batches import simulate
from specsim.shape_tables import tables


CASE = dict(x=1, y=1, requests=[
    dict(id="R", method="tree", limit=3, private_target="abc", drafts={"": ["a"], "ab": []},
         scores={"": [["a", 600]], "ab": []})])
RATE = dict(kind="fixed")


def trace(**rename):
    events = simulate(**CASE, v=RATE, selector="global", batch_budget=2)
    # Substitute every occurrence, including deps, callbacks and nested inputs.
    # Candidate IDs are independent opaque strings and remain unchanged.
    return json.loads(json.dumps(events), object_hook=lambda row: {
        k: ([rename.get(x, x) for x in v] if k == "deps" else
            rename.get(v, v) if isinstance(v, str) else v)
        for k, v in row.items()})


def independent(events):
    check_stream(CASE, "global", 2, RATE, events)


def test_numeric_strings_distinct_and_null_non_work():
    events = trace(**{"1.A.D": "0", "1.A.X": "1", "1.A.V": "01", "1.A.Y": "001"})
    assert all(e["work_id"] is None for e in events if e["stage"] is None)
    independent(events)
    data = tables(events)
    assert [w["work_id"] for w in data["works"]][:4] == ["0", "1", "01", "001"]
    assert data["allocations"][0]["producer"] == "0"
    assert data["steps"][0]["verification"] == "01"
    assert data["summary"][0]["drain_us"] == 18


@pytest.mark.parametrize("audit", [replay, independent])
@pytest.mark.parametrize("bad", [None, "", " \t\u3000", False, True, 1, 1.0, [], {}],
                         ids=["null", "empty", "blank", "false", "true", "int", "float", "list", "dict"])
def test_even_coordinated_invalid_work_ids_fail(audit, bad):
    with pytest.raises(ValueError):
        audit(trace(**{"1.A.V": bad}))


@pytest.mark.parametrize("audit", [replay, independent])
def test_distinct_json_keys_can_collapse_in_csv(audit):
    # Both physical V jobs would be exported as work_id=7 in the same trial.
    with pytest.raises(ValueError):
        audit(trace(**{"1.A.V": 7, "2.A.V": "7"}))


@pytest.mark.parametrize("audit", [replay, independent])
@pytest.mark.parametrize("value", [True, 1.0])
def test_lifecycle_key_equality_is_not_identity(audit, value):
    events = trace(**{"1.A.V": 1})
    next(e for e in events if e["event"] == "release" and e["stage"] == "V")["work_id"] = value
    with pytest.raises(ValueError):
        audit(events)


@pytest.mark.parametrize("audit", [replay, independent])
@pytest.mark.parametrize("fault", ["unknown", "unhashable", "wrong_prior", "producer", "pick",
                                   "snapshot", "consumer", "sync", "source", "callback", "global"])
def test_all_references_bind_to_their_own_work(audit, fault):
    events = trace()

    def find(kind, stage=None):
        return next(e for e in events if e["event"] == kind and e["stage"] == stage)

    if fault in ("unknown", "unhashable", "wrong_prior"):
        dep = {"unknown": "ghost", "unhashable": {}, "wrong_prior": "1.A.D"}[fault]
        for event in events:
            if event["work_id"] == "1.A.Y":
                event["deps"] = [dep]
    elif fault == "producer":
        find("sent")["producer"] = " \t"
    elif fault == "pick":
        find("select")["picks"][0]["producer"] = 1
    elif fault == "snapshot":
        find("draft_read", "D")["snapshot"]["work_id"] = None
    elif fault == "consumer":
        find("start", "V")["inputs"][0]["producer"] = "1.A.X"
    elif fault == "sync":
        find("sync")["verification"] = "1.A.Y"
    elif fault == "source":
        find("start", "Y")["source"] = "1.A.D"
    elif fault == "callback":
        find("target_read", "V")["work_id"] = "1.A.D"
    else:
        find("end")["work_id"] = "1.A.V"
    with pytest.raises(ValueError):
        audit(events)
