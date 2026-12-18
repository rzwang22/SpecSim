"""Independent truncation and schedule checks on 31 short target streams."""

from itertools import product

import pytest

from specsim.e003 import simulate


EOS = "␃"
WORDS = ["".join(word) for depth in range(5) for word in product("xy", repeat=depth)]
# Cover all four-token outputs, plus EOS at every earlier position. The tail
# after a terminal symbol is present on the tape but must never be committed.
TARGETS = [word if len(word) == 4 else (word + EOS).ljust(4, "y") for word in WORDS]
PARENTS = [word for word in WORDS if len(word) < 4]
TABLES = [
    {p: "x" for p in PARENTS},
    {p: "yx"[p.count("y") % 2] for p in PARENTS},
    {p: ("xy" + EOS)[(len(p) + p.count("x")) % 3] for p in PARENTS},
]


def check_run(mode, gamma, limit, target, table, d, v, reverse=False):
    expected = target[:limit]
    if EOS in expected:
        expected = expected[:expected.index(EOS) + 1]
    events = simulate(mode=mode, gamma=gamma, limit=limit, target=target, drafts=table,
                      duration_us={"D": d, "V": v}, reverse=reverse)

    # Infer the cost from actual calls in each window, independently of
    # verdict labels and timing summaries. Every complete-input window commits.
    clock = drafts = forwards = 0
    prefix = ""
    generated, compared, starts, releases = {}, set(), {}, set()
    for row in events:
        event, job, now = row["event"], row["work_id"], row["t_us"]
        if event == "start":
            assert job not in starts and len(prefix) < len(expected)
            starts[job] = now
            if row["stage"] == "D":
                parent = row["branch_id"]
                assert mode != "AR" and drafts < gamma
                assert parent.startswith(prefix) and EOS not in parent and len(parent) < limit
                assert parent == prefix or parent in generated.values()
                assert (row["query_key"], row["offset"]) == (parent, 0)
                assert now == clock + drafts * d
                drafts += 1
            else:
                assert now == clock + (0 if mode == "PEARL" else drafts * d)
                forwards += 1
        elif event == "release":
            assert job not in releases
            assert now == starts[job] + (d if row["stage"] == "D" else v)
            releases.add(job)
        elif event == "result" and row["stage"] == "D":
            parent = row["branch_id"]
            assert job in releases and job not in generated
            assert row["path"] == parent + table[parent]
            generated[job] = row["path"]
        elif event == "compare" and mode == "PEARL":
            assert job in releases
            for offset, binding in enumerate(row["bindings"]):
                producer, path = binding["producer"], binding["path"]
                assert producer not in compared and generated[producer] == path
                assert path[:-1] == expected[:len(prefix) + offset]
                compared.add(producer)
        elif event == "commit":
            assert row["tokens"] and forwards == 1
            prefix += "".join(row["tokens"])
            assert prefix == row["prefix"] == expected[:len(prefix)]
            if mode == "PEARL":
                assert len(compared) == len(prefix)
            clock += max(drafts * d, v) if mode == "PEARL" else drafts * d + v
            assert now == clock
            drafts = forwards = 0

    stop, = [e for e in events if e["event"] == "stop"]
    assert starts.keys() == releases and not (drafts or forwards)
    assert prefix == expected == stop["prefix"]
    assert stop["t_us"] == clock
    assert stop["reason"] == ("eos" if expected.endswith(EOS) else "limit")


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("limit", range(5))
def test_short_complete_inputs(target, limit):
    # 155 groups × (one AR and 3 tables × 3 widths × 3 runs) = 4340 decodes.
    check_run("AR", 1, limit, target, {}, 2, 3)
    for table, gamma in product(TABLES, (1, 2, 3)):
        check_run("SD", gamma, limit, target, table, 2, 3)
        check_run("PEARL", gamma, limit, target, table, 2, 1)
        check_run("PEARL", gamma, limit, target, table, 1, 4, reverse=True)
