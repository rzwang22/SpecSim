"""Independent output oracle for 27 targets × 4 limits × 41 decodes."""

from itertools import product

import pytest

from specsim.e002 import decode


EOS = "␃"
ALPHABET = "xy" + EOS


def draft_table(pattern):
    """Cover every reachable nonterminal prefix without consulting the target."""
    if not pattern:
        return {}
    table = {}
    for depth in range(3):
        offset = depth % len(pattern)
        proposal = pattern[offset:] + pattern[:offset]
        for prefix in product("xy", repeat=depth):
            table["".join(prefix)] = proposal
    return table


@pytest.mark.parametrize("target", list(map("".join, product(ALPHABET, repeat=3))))
@pytest.mark.parametrize("limit", range(4))
def test_short_streams_against_independent_token_oracle(target, limit):
    # Take the public window first. A terminal token in its last slot still wins.
    expected = list(target[:limit])
    reason = "limit"
    if EOS in expected:
        expected = expected[:expected.index(EOS) + 1]
        reason = "eos"

    # AR once, then SD for every length-0, -1, -2 and -3 proposal template.
    variants = [("AR", "")]
    for k in range(4):
        variants.extend(("SD", "".join(p)) for p in product(ALPHABET, repeat=k))
    for mode, pattern in variants:
        context = (target, limit, mode, pattern)
        events = decode(mode=mode, k=len(pattern), limit=limit, target=target,
                        drafts=draft_table(pattern))
        committed = []
        for event in events:
            if event["event"] in {"create", "ready", "start"}:
                assert len(committed) < len(expected), context
            if event["event"] == "commit":
                assert event["tokens"], context
                if not pattern:
                    assert len(event["tokens"]) == 1, context
                committed.extend(event["tokens"])
                assert committed == expected[:len(committed)], context
        assert committed == expected, context
        assert events[-1]["event"] == "stop", context
        assert [e["reason"] for e in events if e["event"] == "stop"] == [reason], context
