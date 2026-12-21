from copy import deepcopy
import pytest
from experiments.E016.matrix import trial
from test_e016_a import setup_case, go, find

KEY = ("4902", "S05", "equal", "U")


@pytest.fixture(scope="module")
def example():
    return trial(KEY)


def check(side, key, raw):
    if side == "input":
        from experiments.E016.reference import verify

        return verify(key, raw)[0]
    from specsim.staged_replay import replay

    return replay(raw["events"])


def seq(log):
    for n, e in enumerate(log, 1):
        e["seq"] = n


@pytest.mark.parametrize("side", ["input", "event"])
@pytest.mark.parametrize(
    "kind",
    [
        "valid",
        "producer",
        "parent",
        "price",
        "early",
        "remove",
        "double",
        "order",
        "unused",
        "future",
        "den",
        "width",
        "ar",
        "zero",
        "step",
        "type",
        "root",
        "receipt",
        "nosource",
        "extra",
        "mismatch",
        "phantom",
        "null",
        "missing",
        "reorder",
    ],
)
def test_fault(example, side, kind):
    key = KEY
    raw, row = deepcopy(example)
    if kind == "ar":
        key = (*key[:-1], "A")
        raw, row = trial(key)
    e = raw["events"]

    def get(k, s=None):
        return find(e, k, s)[0]

    def swap(a, b):
        i, j = e.index(a), e.index(b)
        e[i], e[j] = b, a

    if kind == "valid":
        p = find(e, "pending", "D1")
        swap(p[0], p[1])
        swap(p[1], p[2])
    elif kind == "reorder":
        swap(*find(e, "pending", "D2")[:2])
    elif kind == "producer":
        get("pending", "D1")["producer"] = "1.A.D2"
    elif kind == "parent":
        get("pending", "D2")["parent_id"] = None
    elif kind == "price":
        get("start")["duration_us"] += 1
    elif kind == "early":
        a = get("create", "D2")
        swap(a, e[e.index(a) - 1])
    elif kind == "remove":
        e.remove(get("extension"))
    elif kind == "double":
        e.insert(1, deepcopy(get("create", "D2")))
    elif kind == "order":
        swap(get("select"), get("create", "V"))
    elif kind == "unused":
        get("accept")["path"] = get("pending")["path"]
    elif kind == "future":
        get("start", "D2")["queries"][0]["request_id"] = "future"
    elif kind == "den":
        get("extension")["upper"][1] += 1
    elif kind == "width":
        get("start", "V")["execution"]["band"] += 1
    elif kind == "ar":
        get("create")["stage"] = "D1"
    elif kind == "zero":
        get("start", "D2")["duration_us"] = 0
    elif kind == "step":
        get("arrival")["step"] = 1
    elif kind == "type":
        get("extension")["action"] = 0
    elif kind == "root":
        get("begin")["frozen"][0]["root"] = "x"
    elif kind == "receipt":
        e.insert(3, dict(get("begin"), event="receipt"))
    elif kind == "nosource":
        get("start", "V")["sources"] = []
    elif kind == "extra":
        get("read")["foo"] = None
    elif kind == "mismatch":
        get("verdict")["reason"] = "ar"
    elif kind == "phantom":
        raw, row = trial(("4902", "S01", "equal", "F"))
        key = ("4902", "S01", "equal", "F")
        e = raw["events"]
        x = next(a for a in find(e, "extension") if a["extra"] is None)
        x["extra"] = find(e, "extension")[0]["extra"]
    elif kind == "null":
        get("create")["branch_id"] = ""
    elif kind == "missing":
        del get("select")["rho2"]
    seq(e)
    if kind in ("valid", "reorder"):
        assert check(side, key, raw) == row
    else:
        with pytest.raises(ValueError):
            check(side, key, raw)


@pytest.mark.parametrize("rule", ["L", "F", "U"])
def test_future(rule):
    a = setup_case(rule=rule)
    e = go(a)
    b = deepcopy(a)
    b["source"].second["p", "", "a"] = [("d", 750)]
    other = go(b)
    if rule == "L":
        assert other == e
    else:
        n = find(e, "read", "D2")[0]["seq"] - 1
        assert other[:n] == e[:n] and other[n] != e[n]
    b = deepcopy(a)
    b["requests"][0]["private_target"] = "xbc"
    b["source"].first.update({("p", "x"): [], ("p", "xb"): []})
    n = find(e, "target_read")[0]["seq"] - 1
    assert go(b)[:n] == e[:n]
    b = deepcopy(a)
    b["requests"].append(dict(a["requests"][0], arrival_us=5000, id="z", limit=0))
    assert [x for x in go(b) if x["t_us"] < 5000] == [x for x in e if x["t_us"] < 5000]


def test_oracle_rejects():
    from experiments.E016.reference import audit_proof
    from experiments.E016.bounds import certificate

    c = certificate("S03", "ALF")
    audit_proof(c)
    c["states"][0][3][0][1]["T"] += 1
    with pytest.raises(ValueError):
        audit_proof(c)


def test_registration(example):
    from experiments.E016.reference import verify

    raw, _ = deepcopy(example)
    raw["registrations"][0]["t_us"] = 1
    with pytest.raises(ValueError):
        verify(KEY, raw)


def test_public_boundary(example):
    raw, row = deepcopy(example)
    find(raw["events"], "arrival")[0]["prompt"] = "different"
    assert check("event", KEY, raw) == row
    with pytest.raises(ValueError):
        check("input", KEY, raw)


def test_no_overwrite(tmp_path):
    from experiments.E016.release import build

    with pytest.raises(FileExistsError):
        build(tmp_path)
    assert not list(tmp_path.iterdir())
