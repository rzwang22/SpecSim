import math
import shutil
import pytest
from experiments.E019.probe import requests, execute, replay
from experiments.E019.loss import aggregate
from experiments.E019.reference import DATA, rows
from experiments.E019.cpu import trace
from experiments.E019.tsv import check_tables
from experiments.E019.audit import GRID


def flow(n, a, b=None, mode="gap"):
    x = requests(2 if mode == "future" else 1)
    person = x["requests"][0]
    person["private_target"] = person["private_target"][:n]
    if mode == "zero":
        person["limit"] = 0
    if mode == "eos":
        person["private_target"] = "␃"
    if mode == "future":
        x["requests"][1]["arrival_us"] = 200000
    if mode == "draft":
        x["rule"] = "L"
        x["source"].first.clear()
    x["deadlines"]["S01A"] = dict(first_budget_us=a, period_us=1)
    x["secondary"] = {**x["deadlines"], "S01A": dict(first_budget_us=b or a, period_us=1)}
    return execute(**x)["events"]


@pytest.mark.parametrize(
    "n,a,cut,first,state",
    [
        (0, 4863, 4864, 1, "censored_miss"),
        (0, 4864, 4864, None, "unknown"),
        (0, 4865, 4864, None, "unknown"),
        (1, 4864, 9728, 2, "censored_miss"),
        (1, 1, 9728, 1, "censored_miss"),
    ],
)
def test_censor(n, a, cut, first, state):
    e = flow(n, a)
    z = replay(e)
    p = z["people"]["S01A"]
    assert z["cutoff"] == cut and p["first_late"] == first and p["state"] == state
    assert p["tiered"]["first_late"] == first
    assert p["tiered"]["state"] == state and len(p["tiered"]["late"]) == n
    from experiments.E020.status import observe

    assert observe(e) == z["people"]


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("future", "censored_miss"),
        ("gap", "censored_miss"),
        ("draft", "censored_miss"),
        ("zero", "zero"),
        ("eos", "late"),
        ("full", "late"),
    ],
)
def test_split(mode, expected):
    e = flow(12 if mode in ("draft", "full") else 0, 999999, 1, mode)
    people = replay(e)["people"]
    assert set(people) == {"S01A"}
    p = people["S01A"]
    assert p["state"] in ("zero", "pass", "unknown")
    t = p["tiered"]
    assert t.get("state", "late" if t["first_late"] else "pass") == expected
    from experiments.E020.status import observe

    assert observe(e) == people


@pytest.fixture(scope="module")
def cases():
    v = dict(rows(DATA / "A/cases.gz"))
    return {i: v[i + "-L-0-0-R-base"] for i in ("S01", "S02")}


@pytest.mark.parametrize(
    "w",
    [
        {},
        {"S01": 0},
        {"S01": 2, "S02": -1},
        {"S01": True},
        {"S01": 1.5},
        {"missing": 1},
        [("S01", 1), ("S01", 2)],
    ],
)
def test_weights(cases, w):
    with pytest.raises(ValueError):
        aggregate(cases, w)


def test_valid(cases):
    v = aggregate(cases, {"S01": 1, "S02": 1})
    assert v["sums"][0] == 236460
    assert v == aggregate(cases, [("S02", 1), ("S01", 1)])
    for k in ("means", "p95"):
        assert v[k] == aggregate(cases, {"S01": 3, "S02": 3})[k]
    assert aggregate(cases, {"S02": 0, "S01": 1}) == aggregate(cases, {"S01": 1})


@pytest.mark.parametrize(
    "tag",
    [
        "one",
        "bool",
        "high",
        "negative",
        "boundary",
        "inf",
        "float",
        "duplicated",
        "mask",
        "low-ok",
        "high-ok",
        "below",
        "above",
    ],
)
def test_evidence(tag):
    a = rows(DATA / "trace.gz")
    z = a[0]["target"][0]
    edge = z["edges"][0]
    p = math.exp(-z["margin"])
    if tag in ("one", "bool", "low-ok", "high-ok", "below", "above"):
        edge["p"] = {
            "one": 1,
            "bool": True,
            "low-ok": 1 / (1 + 50276 * p),
            "high-ok": 1 / (1 + p),
            "below": 1 / (1 + 50276 * p) - 1e-9,
            "above": 1 / (1 + p) + 1e-9,
        }[tag]
        edge["u"] = int(edge["p"] * 1000000)
    elif tag == "boundary":
        z["boundary"] += 1
    elif tag == "inf":
        edge["logit"] = float("inf")
    elif tag == "duplicated":
        a[0]["draft"][0]["raw"] = [50277, 50277]
    else:
        z["raw"][0] = {"high": 50304, "negative": -1, "mask": 50303, "float": float(edge["id"])}[tag]
    if tag in ("mask", "low-ok", "high-ok"):
        trace(a)
    else:
        with pytest.raises(ValueError):
            trace(a)


@pytest.mark.parametrize("name", ["deployment", "streams", "people", "totals"])
@pytest.mark.parametrize(
    "mode", ["swap", "unknown", "dup", "extra", "empty", "short", "row", "format", "reverse"]
)
def test_head(tmp_path, name, mode):
    for h in DATA.glob("*.tsv"):
        shutil.copyfile(h, tmp_path / h.name)
    for g in "AC":
        (tmp_path / g).symlink_to(DATA / g, target_is_directory=True)
    p = tmp_path / (name + ".tsv")
    h, *body = p.read_text().splitlines()
    v = h.split("\t")
    if mode == "swap":
        i, j = (8, 11) if name == "deployment" else (0, 1)
        v[i], v[j] = v[j], v[i]
    if mode == "unknown":
        v[0] = "?"
    if mode == "dup":
        v[1] = v[0]
    if mode == "extra":
        v.append("more")
    if mode == "empty":
        v = []
    if mode == "short":
        v.pop()
    if mode == "row":
        body.append(body[0])
    if mode == "format":
        body[0] = body[0].replace("\t0\t", "\t0.0\t", 1)
    if mode == "reverse":
        body.reverse()
    p.write_text("\n".join(["\t".join(v), *body]) + "\n")
    if mode == "reverse":
        check_tables(tmp_path, GRID)
    else:
        with pytest.raises(ValueError):
            check_tables(tmp_path, GRID)
