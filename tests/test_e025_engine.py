"""E025-B. Synthetic durations must go through real Engine.run and remain replayable."""

from copy import deepcopy
import json

import pytest
from experiments.E023.integrity import exact, one
from experiments.E023.population import config
from specsim.priced import execute


def starts(raw):
    return [e for e in raw["events"] if e["event"] == "start" and e["stage"] == "V"]


def commits(raw, j):
    return [e for e in raw["events"] if e["event"] == "commit" and e["step"] == j]


def test_actual_v_charge_and_unchanged_public_quote():
    args = config("1111", "L", "counter")
    try:
        from experiments.E025.engine import simulate
    except ModuleNotFoundError as exc:  # exercise legacy behavior before the new tariff exists
        if exc.name != "experiments.E025.engine":
            raise
        raw = execute(**args)
    else:
        raw = simulate(args)
    first, second = starts(raw)[:2]
    assert first["execution"]["ticks"] == 4711
    assert first["duration_us"] == first["charged"] == 5128
    assert second["t_us"] == 9116
    assert second["duration_us"] == second["charged"] == 5066
    assert first["kv"]["rows"][1]["paths"] == [[644]]
    assert second["kv"]["rows"][1]["paths"] == [[1270], [1643]]


@pytest.fixture(scope="session")
def b_matrix(tmp_path_factory):
    from experiments.E025.engine import generate

    out = tmp_path_factory.mktemp("matrix") / "b"
    generate(out)
    return out


def test_whole_population(b_matrix):
    sums = json.loads((b_matrix / "totals.json").read_bytes())
    assert len(list(exact(b_matrix / "bills.gz", 147))) == 147
    assert len(list(exact(b_matrix / "rounds.gz", 462))) == 462
    assert len(list(exact(b_matrix / "paths.gz", 24))) == 24
    assert set(sums) == {"A", "L", "IT"}
    for t in sums.values():
        assert (t["prompts"], t["outputs"]) == (210, 384)
        assert t["participations"] + t["inherited"] == t["outputs"]
        assert t["k"] == 562 + t["dropped"]
        assert t["u"] - t["k"] == t["reuse"]
        assert t["release"] == 562
        assert t["write_bytes"] == 4096 * t["write"]
        assert t["read_bytes"] == 4096 * t["read"]
        assert t["peak_bytes"] == 4096 * t["peak"]
    assert sum(x["participations"] + x["candidates"] for x in sums.values()) == 1394
    assert sum(x["dropped"] for x in sums.values()) == 242


@pytest.mark.parametrize(
    "rule,work,layout,bills",
    [
        (
            "A",
            [0, 192, 384, 0, 0, 0, 0, 4070],
            [4632, 562, 4896, 584, 67312, 6372, 0, 0],
            [1027312, 966372, -3960, 110, 4180, "554/37"],
        ),
        (
            "L",
            [134, 134, 256, 253, 128, 125, 21, 2554],
            [3241, 687, 3494, 860, 50826, 12250, 36, 5],
            [988022, 949446, -2820, -266, 2288, "19288/1277"],
        ),
        (
            "IT",
            [121, 136, 260, 241, 124, 117, 17, 2582],
            [3261, 679, 3501, 804, 50765, 10819, 22, 2],
            [972039, 932093, -3798, -1216, 1366, "19973/1291"],
        ),
    ],
)
def test_anchored_sums(b_matrix, rule, work, layout, bills):
    x = json.loads((b_matrix / "totals.json").read_bytes())[rule]
    assert [
        x[k] for k in "d v participations candidates inherited dropped second reuse".split()
    ] == work
    assert [x[k] for k in "u k padded_u padded_k rect_u rect_k wide inflated".split()] == layout
    c = x["charges"]
    assert [c["U"], c["K0"], *(c[k] - c["U"] for k in ("K14", "K15", "K16")), x["threshold"]] == bills


@pytest.mark.parametrize(
    "j,owners,h,c,new,shape",
    [
        (1, "AB", [6, 7], [0, 0], [7, 8], [8, 0, 8, 128, 128]),
        (2, "AB", [7, 9], [6, 8], [1, 3], [11, 8, 3, 242, 66]),
        (9, "CB", [6, 18], [0, 17], [8, 1], [18, 17, 8, 648, 400]),
        (10, "CD", [7, 7], [6, 0], [1, 9], [9, 6, 9, 162, 270]),
    ],
)
def test_four_rounds(b_matrix, j, owners, h, c, new, shape):
    raw = one(b_matrix / "raw/1111-L-K0.gz")
    v = starts(raw)[j - 1]["kv"]
    assert [x["owner"] for x in v["rows"]] == ["1111" + i for i in owners]
    assert [x["h"] for x in v["rows"]] == h
    assert [x["c"] for x in v["rows"]] == c
    assert [x["h"] - x["c"] + len(x["paths"]) for x in v["rows"]] == new
    assert [v["shape"][k] for k in ("W", "P", "Q", "rect_u", "rect_k")] == shape
    if j == 1:
        assert [x["paths"] for x in v["rows"]] == [[[247]], [[644]]]
        assert [e["kv"]["after"] for e in commits(raw, j)] == [6, 8]
        assert [e["kv"]["drop"] for e in commits(raw, j)] == [[6], []]
    if j == 10:
        d = commits(raw, j)[1]
        assert [ord(t) - 0xF0000 for t in d["tokens"]] == [253, 3711]
        assert d["kv"]["keep"] == [*range(7), 8]
        assert d["kv"]["drop"] == [7]


def test_registration_follows_release(b_matrix):
    normal, tick = (one(b_matrix / f"raw/{f}.gz") for f in ("1111-L-K0", "tick-K0"))
    for r, t in [(normal, 14182), (tick, 14183)]:
        start = starts(r)[1]
        assert start["t_us"] == 9116
        assert start["execution"] == starts(normal)[1]["execution"]
        assert start["t_us"] + start["charged"] == t
        assert all(e["t_us"] == t for e in commits(r, 2))
        assert next(x["t_us"] for x in r["registrations"] if x["work_id"] == "3.A.D1") == t
    assert tick["events"][-1]["t_us"] == normal["events"][-1]["t_us"] + 1


def test_late_refill(b_matrix):
    fast, slow = (one(b_matrix / f"raw/late-K{lam}.gz") for lam in (0, 16))
    assert [starts(r)[2]["members"] for r in (fast, slow)] == [["1111B"], ["1111C", "1111B"]]
    assert [starts(r)[2]["t_us"] for r in (fast, slow)] == [10114, 10322]
    assert [row["c"] for row in starts(slow)[2]["kv"]["rows"]] == [0, 8]
    naive = fast["events"][-1]["t_us"] + 16 * sum(e["kv"]["shape"]["reuse"] for e in starts(fast))
    assert naive != slow["events"][-1]["t_us"]


@pytest.mark.parametrize("s", ["gap", "zero", "eos"])
def test_release_or_abort(s):
    from experiments.E025.engine import simulate
    from experiments.E025.ledger import replay

    args = config("1111", "A", "partial")
    a = args["requests"][0]
    if s == "gap":
        a["private_target"] = a["private_target"][:1]
    elif s == "zero":
        a["limit"] = 0
    else:
        a["private_target"] = "␃"
    r = simulate(args)
    replay(r)
    stop = next(e for e in r["events"] if e["event"] == "stop" and e["request_id"] == "1111A")
    assert (
        stop["kv"]
        == dict(
            gap=dict(release=6, version=1, abort=1),
            zero=dict(release=0, version=0),
            eos=dict(release=6, version=1),
        )[s]
    )
    if s == "gap":
        assert len(starts(r)) == 2 and stop["t_us"] == 10114
        assert len(commits(r, 2)) == 1 and commits(r, 2)[0]["request_id"] == "1111B"
    assert not any(e["t_us"] >= stop["t_us"] and "1111A" in e["members"] for e in starts(r))


@pytest.mark.parametrize(
    "bad",
    [
        "owner",
        "version",
        "context",
        "swap",
        "step",
        "key",
        "shape",
        "quote",
        "charge",
        "source",
        "release",
        "second",
        "retire",
        "duplicate",
        "early",
        "registered",
        "tariff",
        "bool",
    ],
)
def test_event_only_rejection(b_matrix, bad):
    from experiments.E025.ledger import replay

    raw = one(b_matrix / "raw/1111-L-K0.gz")
    replay(deepcopy(raw))
    events = raw["events"]
    second = commits(raw, 10)[1]
    start = starts(raw)[9]
    v = start["kv"]
    row = v["rows"][1]
    if bad == "owner":
        row["owner"] = "1111B"
    if bad == "version":
        row["version"] += 1
    if bad == "context":
        row["context"][-1] += 1
    if bad == "swap":
        row["paths"].reverse()
    if bad == "step":
        row["step"] -= 1
    if bad == "key":
        v["key"] = "0" * 64
    if bad == "shape":
        v["shape"]["P"] += 1
    if bad == "quote":
        start["execution"]["ticks"] += 1
    if bad == "charge":
        start["charged"] += 1
    if bad == "source":
        start["sources"].reverse()
    if bad == "release":
        next(e for e in events if e["event"] == "stop")["kv"]["release"] += 1
    if bad == "second":
        second["kv"]["keep"][-1] -= 1
    if bad == "retire":
        second["kv"]["drop"] = []
    if bad == "duplicate":
        events.insert(events.index(second), deepcopy(second))
    if bad == "early":
        second["t_us"] -= 1
    if bad == "registered":
        raw["registrations"].pop()
    if bad == "tariff":
        events[0]["kv"]["backend"] = "U"
    if bad == "bool":
        events[0]["kv"]["lam"] = False
    with pytest.raises(ValueError):
        replay(raw)


@pytest.mark.parametrize(
    "terms",
    [dict(backend="U", lam=1), dict(backend="X"), dict(lam=True), dict(lam=-1), dict(bump=False)],
)
def test_invalid_rate(terms):
    from experiments.E025.engine import simulate

    with pytest.raises(ValueError):
        simulate(config("1111", "A", "invalid"), **terms)
