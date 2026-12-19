"""Check actual tape coverage after simulation, separately from event-only replay."""
import pytest

from e004_r1_probe import block, find
from specsim.batch_stats import replay
from specsim.batches import simulate


@pytest.mark.parametrize("spec,output,offset,drain", [
    (block({"": "ab"}), "", 2, 2),
    (block({"": "abc", "abcd": "e"}, limit=6, target="abcdef"), "abcd", 5, 9),
    (block({"": "abc"}, limit=6, target="abcdef"), "abcd", 4, 9),
    (block({"": "abc"}, target="ab"), "ab", 2, 7),
    (block({"": "a␃"}, target="a␃"), "a␃", None, 7),
    (block({"": "ab"}, limit=2), "ab", None, 7),
    (block({}, depth=1) | {"method": "step"}, "", 0, 2),
    (block({}) | {"method": "tree"}, "", 0, 2),
    (block({"": []}, limit=1) | {"method": "tree"}, "a", None, 7),
])
def test_gap_from_input(spec, output, offset, drain):
    events = simulate([spec])
    _, _, requests, total = replay(events)
    assert (requests[0]["output"], requests[0]["gap_offset"], total["drain_us"]) == (output, offset, drain)
    from e005_gaps import check_gaps
    check_gaps([spec], events, requests)


@pytest.mark.parametrize("change", ["joint", "commit", "depth", "target"])
def test_gap_audit_detects_false_evidence(change):
    spec = block({"": "abc"}, target="ab") if change == "target" else block({"": "ab"})
    events = simulate([spec])
    gap = find(events, "gap")
    read = find(events, "draft_read")
    if change == "joint":
        read["provided"] = gap["offset"] = 1
    requests = replay(events)[2]  # Even the joint forgery is internally consistent.
    if change == "commit":
        gap["confirmed"] = requests[0]["output"] = "a"
        events.insert(events.index(gap), dict(event="commit", request_id="T", prefix="a", tokens=["a"]))
    elif change == "depth":
        read["snapshot"]["depth"] = 4
    elif change == "target":
        spec["private_target"] = "abc"
    from e005_gaps import check_gaps
    with pytest.raises(ValueError):
        check_gaps([spec], events, requests)


@pytest.mark.parametrize("field", ["provided", "offset", "gap_offset"])
def test_gap_indices_are_strict_integers(field):
    from e005_gaps import check_gaps

    spec = block({"": "a"})
    events = simulate([spec])
    requests = replay(events)[2]
    record = {"provided": find(events, "draft_read"), "offset": find(events, "gap"),
              "gap_offset": requests[0]}[field]
    record[field] = True
    with pytest.raises(ValueError):
        check_gaps([spec], events, requests)
