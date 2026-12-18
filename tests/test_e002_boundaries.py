"""Small static regressions at the E001-R1 boundary."""

import pytest

from specsim.e001 import run_case
from specsim.stats import summarize


def draft(key, parent, token, *deps):
    return dict(id=key, stage="D", batch=key, parent=parent, token=token, deps=list(deps))


def verify(key, source, *deps):
    return dict(id=key, stage="V", batch=key, consumes={"R": source}, deps=[source, *deps])


@pytest.mark.parametrize("retry", ["before", "unrelated"])
def test_unstarted_retry_does_not_replace_origin(scenario, retry):
    graph, case = scenario("B2")
    case["private_targets"]["R"] = "zxy"
    graph["jobs"] += [draft("child", "ab", "c", "D", "V"), draft(retry, "a", "b", "D", "V")]
    log = run_case(graph, case)
    assert [e["producer"] for e in log if e["event"] == "cancel"
            and e["work_id"] == "child"] == ["D"]
    assert {e["work_id"] for e in log if e["event"] == "start"} == {"D", "V"}


def test_origin_survives_two_commits(scenario):
    graph, case = scenario("B2")
    graph["initial"]["R"] = []
    case["private_targets"]["R"] = "ab"
    graph["jobs"] = [draft("D1", "", "a"), verify("V1", "D1"),
                     draft("D2", "a", "b", "V1"), verify("V2", "D2"),
                     draft("late", "a", "x", "D1", "V2")]
    log = run_case(graph, case)
    assert summarize(log)["outputs"] == {"R": "ab"}
    assert [(e["path"], e["producer"]) for e in log if e["event"] == "cancel"] == [("a", "D1")]


def test_selected_input_is_auditable_even_on_rejection(scenario):
    graph, case = scenario("B2")
    graph["initial"]["R"] = []
    traces = []
    for chosen, other in [("X", "Y"), ("Y", "X")]:
        job = verify("check", chosen, other)
        job["deps"] = ["X", "Y"]
        graph["jobs"] = [draft("X", "", "x"), draft("Y", "", "y"), job]
        log = run_case(graph, case)
        assert summarize(log)["outputs"] == {"R": "z"}
        traces.append([e.get("inputs") for e in log if e["event"] == "start"
                       and e["work_id"] == "check"])
    assert traces == [[{"R": {"producer": "X", "path": "x"}}],
                      [{"R": {"producer": "Y", "path": "y"}}]]


def test_static_replay_gap_does_not_retry(scenario):
    graph, case = scenario("B1")
    graph["jobs"] += [verify("second", "D", "V"), verify("third", "D", "second")]
    events = []
    with pytest.raises(ValueError, match="target replay exhausted"):
        run_case(graph, case, events)
    assert [(e["work_id"], e["tokens"]) for e in events if e["event"] == "commit"] == [
        ("V", ["a"])]
    assert [e["work_id"] for e in events if e["event"] == "start"
            and e["stage"] == "V"] == ["V", "second"]
