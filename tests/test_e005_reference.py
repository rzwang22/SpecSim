"""Independent policy, allocation and per-round matching checks from synthetic input."""

import json
from itertools import product
from pathlib import Path

import pytest

from e005_reference import Tree, decide, optima, reference
from specsim.batches import simulate

POLICIES = ("round_robin", "global", "progress")
SHAPES = (
    {"a": 900, "ab": 700, "abc": 600},
    {"a": 500, "b": 500, "ab": 500},
    {"a": 800, "aa": 400, "ab": 400, "ac": 0},
    {"a": 600, "b": 350, "ac": 300, "bc": 350},
    {"a": 0, "aa": 0},
)
CAPS = ((1, 4), (3, 2), (5, 5))


def order(event):
    return [(p["request_id"], p["path"], p["phase"]) for p in event["picks"]]


def small_batches():
    for left, right, caps, budget in product(SHAPES, SHAPES, CAPS, range(2, 10)):
        trees = [Tree("Z", "", left, caps[0], 750, 2), Tree("A", "", right, caps[1], 1250, 1)]
        yield trees, budget


def fixture(t, reverse=False):
    items = sorted(t.scores.items(), reverse=reverse)
    # The private first token ends this round, even for roots without any picks.
    return dict(id=t.rid, method="tree", depth=3, budget=t.cap, goal=t.goal, phase_cap=t.phase_cap,
                limit=3, private_target="␃", drafts={"": [p for p, _ in items]}, scores={"": items})


def test_all_small_batches():
    cases = combinations = tied = 0
    for trees, budget in small_batches():
        best, count, ways = optima(trees, [list(t.subsets()) for t in trees], budget-2, set())
        optimum = sum(trees[i].scores[p] for i, p in best)
        cases += 1
        combinations += count
        tied += ways > 1
        for policy in POLICIES:
            expected = decide(trees, budget, policy)
            for reverse in (False, True):
                events = simulate([fixture(t, reverse) for t in trees], m=2,
                                  batch_budget=budget, selector=policy)
                (choice,) = [e for e in events if e["event"] == "select"]
                assert order(choice) == expected, (policy, trees, budget, reverse)
                chosen = sum(t.scores[p] for t in trees for r, p, _ in expected if t.rid == r)
                assert choice["score"] == chosen <= optimum
                if policy == "global":
                    assert chosen == optimum
    assert tied > 0
    print(f"{cases} batches, {combinations} feasible joint sets, {tied} tied optima, "
          f"{cases * 2 * len(POLICIES)} simulations")


def check(case, policy):
    drafts, decisions, verdicts, commits, gaps, stops = reference(case, policy)
    events = simulate(case["requests"], m=case["m"], batch_budget=case["batch_budget"],
                      x=case["x"], y=case["y"], selector=policy)

    def rows(event, key, value):
        subset = [e for e in events if e["event"] == event]
        result = {key(e): value(e) for e in subset}
        assert len(result) == len(subset)
        return result

    def member(e):
        return e["step"], e["request_id"]

    def rid(e):
        return e["request_id"]

    def draft(e):
        return e["t_us"], e["snapshot"]["prefix"], {n["path"]: n["score"] for n in e["nodes"]}

    assert rows("draft_read", member, draft) == drafts
    assert rows("select", lambda e: e["step"], order) == decisions
    assert rows("verdict", member, lambda e: (
        e["t_us"], e["branch_id"], e["matched"], e["extra"], e["reason"])) == verdicts
    reads, accepted = {}, {}
    for key, (t, root, matched, token, reason) in verdicts.items():
        suffix = [p[-1] for p in matched]
        if reason != "accepted":
            suffix.append(token)  # Missing target still records an empty read.
        for i, char in enumerate(suffix, start=len(root)):
            reads[key, i] = (t, char)
        for path in matched:
            accepted[key, path] = t+case["y"]
    assert rows("target_read", lambda e: (member(e), e["offset"]),
                lambda e: (e["t_us"], e["token"])) == reads
    assert rows("accept", lambda e: (member(e), e["path"]), lambda e: e["t_us"]) == accepted
    assert rows("commit", member, lambda e: (e["t_us"], e["prefix"], e["tokens"])) == commits
    assert rows("gap", rid, lambda e: (e["reason"], e["confirmed"], e["offset"])) == gaps
    assert rows("stop", rid, lambda e: (e["t_us"], e["prefix"], e["reason"])) == stops
    assert events[-1]["covered"] == (not gaps)
    for e in events:
        if e["event"] != "select":
            continue
        picks = decisions[e["step"]]
        members = [r for (step, r) in drafts if step == e["step"]]
        assert [a["request_id"] for a in e["allocations"]] == members
        assert e["rows"] == len(members)+len(picks)
        assert e["idle"] == case["batch_budget"]-e["rows"]
        for row in e["allocations"]:
            r = row["request_id"]
            _, root, scores = drafts[e["step"], r]
            own = [(scores[p], phase) for who, p, phase in picks if who == r]
            goal = next(s["goal"] for s in case["requests"] if s["id"] == r)
            score = sum(v for v, _ in own)
            first = sum(v for v, phase in own if phase == 1)
            assert (row["root"], row["rows"], row["score"]) == (root, len(own)+1, score)
            assert row["phase_left"] == max(0, goal-first)
            assert row["final_left"] == max(0, goal-score)
    return sum(len(e["tokens"]) for e in events if e["event"] == "commit" and e["step"] == 1)


def formal():
    cases = json.loads(Path("experiments/E005/cases.json").read_text())["cases"]
    return [pytest.param(c, p, id=f"{c['id']}-{p}") for c in cases for p in c["policies"]]


@pytest.mark.parametrize("case,policy", formal())
def test_formal_logical_history(case, policy):
    check(case, policy)


@pytest.mark.parametrize("targets,first", [
    (("abcd", "xxxx", "abcd"), (5, 6, 6)),
    (("xxxx", "abcd", "abcd"), (5, 3, 6)),
    (("abcd", "abcd", "xxxx"), (5, 6, 3)),
])
def test_each_policy_can_finish_last_in_first_round(targets, first):
    requests = []
    for rid, score, goal, target in zip("RST", [900, 700, 500], [0, 0, 1500], targets, strict=True):
        paths = ["a", "ab", "abc"]
        tails = {p: [] for p in ["a", "ab", "abc", "x", "xx", "xxx"]}
        requests.append(dict(id=rid, method="tree", depth=3, budget=4, goal=goal, phase_cap=3,
                             limit=4, private_target=target, drafts={"": paths, **tails},
                             scores={"": [(p, score) for p in paths]}))
    case = dict(requests=requests, m=3, batch_budget=6, x=0, y=0)
    assert tuple(check(case, p) for p in POLICIES) == first
