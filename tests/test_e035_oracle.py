"""Independent character oracle. 40 targets × 5 limits × 5 methods."""

from itertools import product

import pytest

from specsim.e035 import simulate


EOS = "␃"
TARGETS = ["".join(chars) for n in range(4) for chars in product("ab" + EOS, repeat=n)]
PROMPT = "xyabxy"
CHAIN = "ab" + EOS
BRANCHES = ("a", "aa", "ab", "ab" + EOS, "b", "ba")


def inputs(limit):
    """Full draft tapes for *every* nonterminal prefix, independent of target."""
    roots = ["".join(chars) for n in range(limit) for chars in product("ab", repeat=n)]
    pool = {r: [r + s for s in BRANCHES if len(r + s) <= limit] for r in roots}
    # Leave ba out of the selected tree even when the public pool contains it.
    selected = {r: [p for p in paths if p != r + "ba"] for r, paths in pool.items()}
    return {
        "ar": {},
        "step": {"table": {r: CHAIN[len(r) % 3] for r in roots}},
        "block": {"table": {r: CHAIN[len(r) % 3:] for r in roots}},
        "ngram": {"prompt": PROMPT},
        "tree": {"table": pool, "selection": selected},
    }


def check(method, target, limit, options):
    # Only the independent oracle reads the complete private tape for this check.
    expected = target[:limit]
    reason = "limit" if len(expected) == limit else "target_uncovered"
    if EOS in expected:
        expected = expected[:expected.index(EOS) + 1]
        reason = "eos"

    events = simulate(method=method, target=target, limit=limit, **options)
    context = method, target, limit
    committed = []
    for e in events:
        if e["event"] == "commit":
            assert e["tokens"], context
            committed.extend(e["tokens"])
            assert committed == list(expected[:len(committed)]), context
    stop, = [e for e in events if e["event"] == "stop"]
    assert committed == list(expected) and stop["prefix"] == expected, context
    assert stop["reason"] == reason, context

    # Independently predict the first V from public, prefix-closed suffix sets.
    verdicts = [e for e in events if e["event"] == "verdict"]
    if not limit:
        assert not verdicts and not any(e["event"] == "start" for e in events), context
        return
    candidates = {
        "ar": (), "step": ("a", "ab", CHAIN), "block": ("a", "ab", CHAIN),
        "ngram": ("a", "ab"), "tree": BRANCHES[:-1],
    }[method]
    matches = [expected[:i] for i in range(1, len(expected) + 1) if expected[:i] in candidates]
    assert verdicts[0]["matched"] == matches, context
    assert verdicts[0]["extra"] == expected[len(matches):len(matches) + 1], context


@pytest.mark.parametrize("limit", range(5))
def test_short_sequences(limit):
    for method, options in inputs(limit).items():
        for target in TARGETS:
            check(method, target, limit, options)


@pytest.mark.parametrize("method", ["step", "block", "tree"])
def test_missing_second_round_tape(method):
    # Submit b by correction, then encounter a missing draft at the new root.
    options = {"table": {"": ["a"] if method == "tree" else "a"}}
    events = simulate(method=method, target="ba", limit=2, max_depth=1, **options)
    assert [e["tokens"] for e in events if e["event"] == "commit"] == [["b"]]
    assert [e["stage"] for e in events if e["event"] == "release"] == ["D", "V", "D"]
    stop, = [e for e in events if e["event"] == "stop"]
    assert (stop["prefix"], stop["reason"], stop["t_us"]) == ("b", "draft_uncovered", 9)
