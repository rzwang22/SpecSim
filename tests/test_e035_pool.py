"""Acceptance contract for a physical call and a pool of logical nodes."""
from copy import deepcopy
from dataclasses import replace

import pytest

from specsim.proposals import DraftResult, paths_result, run_pool
from specsim.pool_stats import replay


def fork(snapshot):
    return paths_result(snapshot, ("a", "ab", "ax"))


def test_partial_use_and_publication_barrier():
    events = []
    reads = []

    def draft(snapshot):
        assert events[-1]["event"] == "release"
        reads.append((events[-1]["t_us"], snapshot.prefix, snapshot.nodes))
        return fork(snapshot)

    def select(root, nodes):
        assert root == ""
        assert len(nodes) == 3
        assert sum(e["event"] == "pending" for e in events) == 3
        return tuple(n.node_id for n in nodes)

    class Guard(str):
        def __len__(self):
            raise AssertionError("private length queried")

        def __getitem__(self, key):
            assert key.stop == key.start + 1
            assert events[-1]["t_us"] == 7
            assert events[-1]["event"] in ("release", "target_read")
            reads.append(key.start)
            return super().__getitem__(key)

    run_pool(drafter=draft, selector=select, target=Guard("abc"), limit=3, events=events)
    assert reads == [(2, "", ()), 0, 1, 2]
    works, nodes, rounds, total = replay(events)
    assert [w["duration_us"] for w in works] == [2, 5]
    assert len({n["producer"] for n in nodes}) == 1
    assert len({n["node_id"] for n in nodes}) == 3
    assert total["accepted"] == 2 and total["partial_drafts"] == 1
    assert total["draft_busy_us"] == 2 and total["verify_busy_us"] == 5
    assert rounds[0]["rows"] == 4 and rounds[0]["output"] == "abc"


@pytest.mark.parametrize("fault", ["id", "dangling", "cycle", "sibling", "eos", "request",
                                   "producer", "round", "depth", "capacity", "token", "path"])
def test_illegal_group_is_charged_but_never_partly_published(fault):
    events = []

    def bad(s):
        a, b, x = fork(s).nodes
        if fault == "id":
            b = replace(b, node_id=x.node_id)
        if fault == "dangling":
            b = replace(b, parent_id="absent")
        if fault == "cycle":
            b, x = replace(b, parent_id=x.node_id), replace(x, parent_id=b.node_id)
        if fault == "sibling":
            b = replace(b, token="x", path="ax")
        if fault == "eos":
            a = replace(a, token="␃", path="␃")
            b, x = replace(b, path="␃b"), replace(x, path="␃x")
        if fault == "request":
            b = replace(b, request_id="S")
        if fault == "producer":
            x = replace(x, producer="unknown")
        if fault == "round":
            b = replace(b, round_id=2)
        if fault == "token":
            b = replace(b, token="")
        if fault == "path":
            b = replace(b, path="b")
        return DraftResult("hit", (a, b, x))

    with pytest.raises(ValueError):
        run_pool(drafter=bad, target="abc", limit=3, events=events,
                 max_depth=1 if fault == "depth" else 3, capacity=2 if fault == "capacity" else 3)
    assert [(e["event"], e["t_us"]) for e in events
            if e["event"] in ("start", "complete", "release")] == [
                ("start", 0), ("complete", 2), ("release", 2)]
    assert not any(e["event"] == "pending" or e["stage"] == "V" for e in events)


@pytest.mark.parametrize("choice", ["unknown", "duplicate", "parent", "budget"])
def test_invalid_selection_cannot_start_verification(choice):
    events = []

    def selector(root, nodes):
        assert root == ""
        ids = {n.path: n.node_id for n in nodes}
        return {"unknown": ("wrong",), "duplicate": (ids["a"],) * 2,
                "parent": (ids["ab"],), "budget": tuple(ids.values())}[choice]

    with pytest.raises(ValueError):
        run_pool(drafter=fork, selector=selector, target="abc", limit=3, budget=3, events=events)
    assert [e["stage"] for e in events if e["event"] == "start"] == ["D"]


def test_initial_nodes_have_ids_without_a_charge():
    stream = run_pool(drafter=None, initial=("a", "ax"), target="ax", limit=2)
    works, nodes, _, total = replay(stream)
    assert len(works) == 1 and total["accepted"] == 2 and total["drain_us"] == 5
    assert len(nodes) == 2 and all(n["producer"] is None for n in nodes)


@pytest.mark.parametrize("protocol", ["ASYNC", "PEARL"])
def test_reject_unsupported_protocol_before_dispatch(protocol):
    events = []
    with pytest.raises(ValueError, match="serial"):
        run_pool(drafter=fork, target="ab", limit=2, protocol=protocol, events=events)
    assert events == []


@pytest.mark.parametrize("fault", ["source", "accept", "selection", "cost", "release", "read"])
def test_corrupt_stream_rejected(fault):
    stream = deepcopy(run_pool(drafter=fork, target="abc", limit=3,
                               selector=lambda root, ns: tuple(n.node_id for n in ns if n.path != "ax")))

    def first(name):
        return next(e for e in stream if e["event"] == name)

    if fault == "source":
        first("pending")["producer"] = "forged"
    if fault == "accept":
        a, b = (e for e in stream if e["event"] == "accept")
        b["node_id"] = a["node_id"]
    if fault == "selection":
        first("select")["selected"][-1] = next(e["node_id"] for e in stream
                                               if e["event"] == "pending" and e["path"] == "ax")
    if fault == "cost":
        first("start")["duration_us"] += 1
    if fault == "release":
        first("release")["t_us"] -= 1
    if fault == "read":
        first("target_read")["token"] = "x"
    with pytest.raises(ValueError):
        replay(stream)


def test_old_path_can_become_root_via_ar():
    def draft(s):
        if not s.prefix:
            return paths_result(s, ("a", "ab", "abc"))
        return DraftResult("miss")

    events = run_pool(drafter=draft, selector=lambda root, ns: (ns[0].node_id,) if ns else (),
                      target="abcd", limit=4)
    assert [e["snapshot"]["prefix"] for e in events
            if e["event"] == "draft_read"] == ["", "ab", "abc"]
    assert replay(events)[-1]["output"] == "abcd"


def test_no_recycling_node_ids_after_retirement():
    events = []

    def draft(s):
        if not s.prefix:
            return paths_result(s, ("a",))
        n, = paths_result(s, ("abc",)).nodes
        return DraftResult("hit", (replace(n, node_id="r1.D1/a"),))

    with pytest.raises(ValueError, match="identity"):
        run_pool(drafter=draft, target="abc", limit=3, events=events)
    assert [e["stage"] for e in events if e["event"] == "release"] == ["D", "V", "D"]


def test_first_incomplete_call_stops_and_charges():
    events = run_pool(drafter=lambda s: DraftResult("draft_uncovered"), target="abc", limit=3)
    assert replay(events)[-1]["stop_reason"] == "draft_uncovered"
    assert events[-1]["t_us"] == 2


def test_step_snapshots_are_immutable_and_visible_only_after_completion(monkeypatch):
    from dataclasses import FrozenInstanceError

    from specsim.proposals import PoolPolicy

    observations, charges, events = [], [], []
    decide = PoolPolicy.__call__

    def inspect(self, view):
        observations.append((view.now_us, tuple(n.path for n in view.nodes)))
        return decide(self, view)

    def latency(work):
        charges.append((work.stage, work.parent, work.token, work.selected))
        return 3

    def step(s):
        assert events[-1]["event"] == "release"
        with pytest.raises(FrozenInstanceError):
            s.parent = "swap"
        path = s.parent + ("b" if s.nodes else "a")
        return paths_result(s, (path,), more=not s.nodes)

    monkeypatch.setattr(PoolPolicy, "__call__", inspect)
    run_pool(drafter=step, target="ab", limit=2, events=events, latency=latency)
    assert observations == [(0, ()), (3, ("a",)), (6, ("a", "ab")), (9, ())]
    assert charges == [("D", "", "", None), ("D", "a", "", None),
                       ("V", "", "", ("r1.D1/a", "r1.D2/ab"))]
    assert replay(events)[-1]["drain_us"] == 9


@pytest.mark.parametrize("status", ["miss", "draft_uncovered"])
def test_result_cannot_claim_a_gap_with_published_nodes(status):
    events = []
    with pytest.raises(ValueError):
        run_pool(drafter=lambda s: replace(fork(s), status=status),
                 target="abc", limit=3, events=events)
    assert events[-1]["event"] == "release" and events[-1]["t_us"] == 2
    assert all(e["event"] != "pending" for e in events)


def test_empty_selection_cannot_accept_unselected_nodes():
    events = run_pool(drafter=None, initial=("a", "ab"), target="ab", limit=2,
                      selector=lambda root, nodes: (), budget=1)
    _, nodes, _, totals = replay(events)
    assert totals["ar_tokens"] == 2 and totals["accepted"] == 0
    assert [n["status"] for n in nodes] == ["unselected", "unselected"]


def test_replay_rejects_unselected_match_even_when_selection_and_start_agree():
    stream = run_pool(drafter=fork, target="abc", limit=3,
                      selector=lambda root, ns: tuple(n.node_id for n in ns if n.path != "ax"))
    x = next(e["node_id"] for e in stream if e["event"] == "pending" and e["path"] == "ax")
    for e in stream:
        if e["stage"] == "V" and e["event"] in ("select", "start"):
            e["selected"][-1] = x
            if e["event"] == "start":
                e["paths"][-1] = "ax"
    with pytest.raises(ValueError, match="verdict"):
        replay(stream)
