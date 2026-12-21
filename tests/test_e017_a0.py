from copy import deepcopy
import pytest
from experiments.E017.probe import short, changed, KEY, trial, execute, fit, replay, reference
from experiments.E016.event_check import audit as events
from experiments.E013.work import save


@pytest.mark.parametrize("step", [-1, 0, False, True, 1, 99, 11, 14])
def test_flip(step):
    raw, _ = changed(step if step in (11, 14) else 0)
    if step in (11, 14):
        assert reference.verify(KEY, raw, raw["events"][0]["case_id"], flip=step)[0]["people"]["S01C"][
            "response"
        ] == (86312 if step == 11 else 87585)
    else:
        with pytest.raises(ValueError):
            reference.verify(KEY, raw, raw["events"][0]["case_id"], flip=step)


@pytest.mark.parametrize("fault", ["empty", "member", "root", "receipt", "twice", "unspent", "fixed"])
def test_grant(fault):
    raw, _ = changed(11)
    plan = raw["plan"]
    if fault == "empty":
        plan.clear()
    if fault == "member":
        plan[0]["members"].reverse()
    if fault == "root":
        plan[0]["roots"] = [""]
    if fault == "receipt":
        raw["events"] = [x for x in raw["events"] if x["event"] != "receipt"]
    if fault in ("twice", "unspent", "fixed"):
        plan.append(dict(plan[0], step={"twice": 11, "unspent": 100, "fixed": 14}[fault]))
    with pytest.raises(ValueError):
        reference.verify(KEY, raw, raw["events"][0]["case_id"], flip=11)


def test_choice():
    from experiments.E016.derived import choose

    assert choose() == ["S01C", "flip/2000-S01-equal-U-11", 86399, 87498, 86312]


@pytest.mark.parametrize("when", [0, 1, 100, 4964, 7000])
def test_arrival(when):
    a = short(when)
    raw = execute(**a)
    assert raw == execute(**a, reverse=True)
    assert replay(raw["events"])["ticks"] == (4811 if not when else max(4964, when) + 4964)
    if when == 1:
        for x in raw["events"]:
            if x["request_id"] == "Q" and x["event"] in ("arrival", "enqueue"):
                x["t_us"] = 0
        with pytest.raises(ValueError):
            replay(raw["events"])


@pytest.mark.parametrize(
    "fault", ["swap", "parent", "duplicate", "missing", "reason", "path", "barrier"]
)
@pytest.mark.parametrize("side", [0, 1])
def test_retire(side, fault):
    key = ("4902", "S01", "equal", "F")
    raw, row = trial(key)
    log = raw["events"]
    a, b = [
        j
        for j, x in enumerate(log)
        if x["step"] == 4
        and x["request_id"] == "S01A"
        and x["event"] == "retire"
        and x["producer"].endswith("D1")
    ]
    if fault == "swap":
        log[a], log[b] = log[b], log[a]
    if fault == "parent":
        log[a : b + 3] = log[b + 1 : b + 3] + log[a : b + 1]
    if fault == "duplicate":
        log[b] = dict(log[a])
    if fault == "missing":
        log.pop(b)
    if fault == "reason":
        log[a]["reason"], log[b]["reason"] = log[b]["reason"], log[a]["reason"]
    if fault == "path":
        log[a]["path"] = "x"
    if fault == "barrier":
        log[a - 1], log[a] = log[a], log[a - 1]
    for n, e in enumerate(log, 1):
        e["seq"] = n

    def read():
        return reference.verify(key, raw)[0] if side else replay(log)

    if fault == "swap":
        assert read() == row
    else:
        with pytest.raises(ValueError):
            read()


@pytest.mark.parametrize(
    "fault",
    [
        "total",
        "plus",
        "extra",
        "missing",
        "bool",
        "zero",
        "negative",
        "shape",
        "source",
        "nested",
        "unused",
        "context",
    ],
)
@pytest.mark.parametrize("mode", ["empty", "A", "L"])
def test_before(monkeypatch, fault, mode):
    from specsim.engine import Engine

    a = short(0)
    if mode == "empty":
        a["requests"] = []
    else:
        a["rule"] = mode
    d = a["fees"]
    if fault in ("total", "plus"):
        d["total"] = 1 if fault == "total" else 301
    if fault == "extra":
        d["c"] = 1
    if fault == "missing":
        del d["b"]
    if fault in ("bool", "zero", "negative"):
        d["b"] = {"bool": True, "zero": 0, "negative": -2}[fault]
    if fault in ("shape", "source", "nested", "unused"):
        d = a["fees"] = deepcopy(fit()[1])
        k = "D2/4/3"
        if fault == "shape":
            del d[k]
        if fault == "source":
            d[k][1] = "other"
        if fault == "nested":
            d[k] = [1]
        if fault == "unused":
            d[k][0] = False
    if fault == "context":
        a["curve"] = None
    monkeypatch.setattr(Engine, "run", lambda *x: pytest.fail("late check"))
    with pytest.raises(ValueError):
        execute(**a)


def test_immutable():
    a = short(0)
    d = a["fees"] = deepcopy(fit()[1])
    raw = execute(**a)
    old = deepcopy(raw)
    d["D2/4/3"][0] += 1
    assert raw == old


def test_duplicate(tmp_path):
    raw, row = trial(KEY)
    i = raw["events"][0]["case_id"]
    for f in ("tables", "raw"):
        (tmp_path / f).mkdir()
    save(tmp_path / "tables/cases.gz", [[i, row], [i, row]])
    save(tmp_path / "raw/x.gz", [raw])
    with pytest.raises(ValueError):
        events(tmp_path)


@pytest.mark.parametrize(
    "fault", ["append", "delete", "label", "id", "sign", "hold", "fit", "threshold", "scan", "diag"]
)
def test_derived(fault):
    from experiments.E016.derived import validate, contents

    a = deepcopy(contents())
    validate(a)
    p = a["pairs"]
    if fault == "append":
        p.append(p[0])
    if fault == "delete":
        p.pop()
    if fault == "label":
        p[0][1] = "保留"
    if fault == "id":
        p[0][6] = "S02C"
    if fault == "sign":
        next(x for x in p if x[7])[7] *= -1
    if fault == "hold":
        a["fit"]["0"]["V"]["ar_keys"] += 1
    if fault == "fit":
        a["fit"] = {}
    if fault == "threshold":
        a["scan"][-2][-1] += 16
    if fault == "scan":
        a["scan"][0][-1] += 123456
    if fault == "diag":
        a["diagnostic"] = {}
    with pytest.raises(ValueError):
        validate(a)


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "extra",
        "tuple",
        "label",
        "negative",
        "badtype",
        "total",
        "a",
        "v",
        "vwidth",
        "vdomain",
    ],
)
def test_bad_wire(change):
    from specsim.staged_replay import encode
    from hashlib import sha256

    log = execute(**short())["events"]
    h = log[0]
    h["fees"] = d = deepcopy(fit()[1])
    if change == "missing":
        d.pop("D2/4/3")
    if change == "extra":
        d["future"] = [7, "bin"]
    if change == "tuple":
        d["D2/4/3"] = [7]
    if change == "label":
        d["D2/4/3"][1] = "member"
    if change == "negative":
        d["D2/4/3"][0] = -1
    if change == "badtype":
        d["D2/4/3"][0] = True
    if change == "total":
        h["fees"] = dict(a=100, b=200, total=1)
    if change == "a":
        h["fees"] = dict(a=100, b=False)
    if change.startswith("v"):
        h["fees"] = dict(a=100, b=200)
        ctx = h["context"]
        for field in ("charge", "quote"):
            if change == "v":
                ctx[field][-1][0] = False
            if change == "vwidth":
                ctx[field].pop()
            if change == "vdomain":
                ctx[field][-1][1] = "count"
        del ctx["sha256"]
        ctx["sha256"] = sha256(encode(ctx)).hexdigest()
    with pytest.raises(ValueError):
        replay(log)


@pytest.mark.parametrize("tick", [0, 1, 100, 4964, 4965, 10001])
def test_full_order(tick):
    a = short(0)
    for i in "RSZ":
        a["requests"].append(dict(a["requests"][0], id=i, arrival_us=tick, limit=int(i != "Z")))
        a["source"].first[i, ""] = []
    raw = execute(**a)
    assert raw == execute(**a, reverse=True)
    e = raw["events"]
    assert [x["request_id"] for x in e if x["event"] == "arrival"] == list("PQRSZ")
    assert [x["request_id"] for x in e if x["event"] == "admit"] == list("PQRS")
    assert replay(e)["n"]["eligible"] == 4


def test_normal_ablation():
    log = execute(**(short(0) | dict(fees=dict(a=100, b=200, total=300))))["events"]
    assert replay(log)["ticks"] == 5011
