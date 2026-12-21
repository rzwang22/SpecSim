import pytest
from copy import deepcopy
from experiments.E017.matrix import trial, starts, measure, config
from experiments.E017.hand import setup
from specsim.switching import execute

K = ("orig", "4902", 125, "S05", "equal", "IT")


def readers():
    from specsim.switch_replay import replay
    from experiments.E017.reference import verify

    return replay, verify


def both(x, k, step=None):
    replay, verify = readers()
    for fn in (lambda: replay(x["events"]), lambda: verify(k, x, step)):
        with pytest.raises(ValueError):
            fn()


def renum(log):
    for j, e in enumerate(log, 1):
        e["seq"] = j


@pytest.mark.parametrize(
    "a,p,t,r",
    [
        ("orig", "4902", 125, "IT"),
        ("gap", "4902", 500, "T"),
        ("spread", "4902", 500, "C"),
        ("burst", "4902", 0, "CT"),
        ("orig", "13013", 0, "L"),
        ("orig", "2000", 1250, "A"),
        ("orig", "shape", 0, "I"),
    ],
)
def test_matches(a, p, t, r):
    replay, verify = readers()
    k = (a, p, t, "S02", "tiered", r)
    x, row = trial(k)
    assert x == execute(**config(k), reverse=True)
    assert row == replay(x["events"]) == verify(k, x)


@pytest.mark.parametrize(
    "kind",
    "omit extra early denominator fake_free C_queue T_any I_reset draft_AR D_short commit".split(),
)
def test_reject(kind):
    readers()
    k = K
    if kind == "fake_free":
        k = (*K[:2], 0, *K[3:])
    if kind == "C_queue":
        k = (*K[:-1], "C")
    x, _ = trial(k)
    log = x["events"]

    def find(tag, s):
        return next(e for e in log if e["event"] == tag and e["stage"] == s)

    bs = starts(x)
    if kind == "omit":
        log[:] = [e for e in log if e["stage"] != "W"]
    elif kind == "early":
        a = log.index(find("release", "W"))
        log[a], log[a + 1] = log[a + 1], log[a]
    elif kind == "extra":
        log.insert(1, deepcopy(find("create", "W")))
    elif kind == "denominator":
        find("select", None)["winner"]["T"] += 125
    elif kind == "fake_free":
        log.insert(1, next(e for e in trial(K)[0]["events"] if e["stage"] == "W"))
    elif kind == "C_queue":
        next(e for e in bs if not e["triggers"]["C"] and e["t_us"] > 11000)["triggers"]["C"] = True
    elif kind == "T_any":
        next(e for e in bs if not e["triggers"]["T"] and min(z["remaining"] for z in e["frozen"]) == 1)[
            "triggers"
        ]["T"] = True
    elif kind == "I_reset":
        next(e for e in bs[1:] if e["triggers"]["C"])["triggers"]["I"] = True
    elif kind == "draft_AR":
        log.insert(9, deepcopy(find("read", "D1")))
    elif kind == "D_short":
        find("start", "D1")["duration_us"] -= 1
    elif kind == "commit":
        find("commit", "V")["t_us"] += 1
    renum(log)
    both(x, k)


def test_reorder():
    replay, verify = readers()
    x, y = trial(K)
    log = x["events"]
    j = next(
        j
        for j, (a, b) in enumerate(zip(log, log[1:]))
        if a["event"] == b["event"] == "retire" and a["request_id"] == b["request_id"]
    )
    log[j], log[j + 1] = log[j + 1], log[j]
    renum(log)
    assert verify(K, x) == y == replay(log)
    log[j]["reason"] = "unknown"
    both(x, K)


@pytest.mark.parametrize("bad", ["grant", "hash", "authorization", "plan", "misuse", "receipt"])
def test_forced(bad):
    replay, verify = readers()
    k = (*K[:2], 0, *K[3:])
    x, y = trial(k, starts(trial(k)[0])[0])
    log = x["events"]
    assert verify(k, x, 1) == y == replay(log)
    e = next(e for e in log if e["event"] == "receipt")
    if bad in ("misuse", "plan"):
        if bad == "plan":
            x["plan"] = []
        with pytest.raises(ValueError):
            verify(k, x, None if bad == "misuse" else 1)
        assert replay(log) == y
        return
    if bad == "grant":
        e["grant"]["slots"] = []
    if bad == "hash":
        e["authorization"] = None
    if bad == "authorization":
        log[0]["authorization"] = None
    if bad == "receipt":
        log.remove(e)
        renum(log)
    both(x, k, 1)


@pytest.mark.parametrize("kind", "gap target eos zero empty idle arrival same_release".split())
def test_small(kind):
    replay, _ = readers()
    kw = setup("I", 125, False, {"idle": 20000, "arrival": 4900, "same_release": 4989}.get(kind))
    p = kw["requests"][0]
    if kind == "gap":
        del kw["source"].first["p", "a"]
    if kind == "target":
        p["private_target"] = "a"
    if kind == "eos":
        p["private_target"] = "␃"
    if kind == "zero":
        p["limit"] = 0
    if kind == "empty":
        kw["requests"] = []
    log = execute(**kw)["events"]
    assert replay(log) == measure(log)
    if kind == "idle":
        last = next(e for e in log if e["event"] == "begin" and e["t_us"] == 20000)
        last["previous"] = None
        with pytest.raises(ValueError):
            replay(log)


@pytest.mark.parametrize("kind", "drop copy rename wait registered".split())
def test_local_rehash(kind):
    from experiments.E017.event_check import checkcase, unique
    from experiments.E017.reference import verify, table

    x, y = trial(K)
    c = x["events"][0]["case_id"]
    original = [[c, y]]
    actual = deepcopy(original)
    if kind in ("copy", "drop", "rename"):
        if kind == "copy":
            actual += actual
        if kind == "drop":
            actual.clear()
        if kind == "rename":
            actual[0][0] = "other"
        with pytest.raises(ValueError):
            table(actual, original, "cases")
        if kind == "copy":
            with pytest.raises(ValueError):
                unique(actual)
        return
    if kind == "wait":
        actual[0][1]["people"]["S05A"]["wait"] += 1
    else:
        x["registrations"][0]["t_us"] += 1
    with pytest.raises(ValueError):
        checkcase(c, x, actual[0][1])
    with pytest.raises(ValueError):
        table(actual, [[c, verify(K, x)]], "input")


def test_safe(tmp_path):
    from experiments.E017.release import build

    with pytest.raises(FileExistsError):
        build(tmp_path)
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "absent")
    with pytest.raises(FileExistsError):
        build(link)
