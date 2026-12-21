import pytest
from copy import deepcopy
from experiments.E018.matrix import trial, key, hand, label
from experiments.E018.bench import work, prices, DATA
from experiments.E018.snapshot import expand
from experiments.E013.work import read


@pytest.mark.parametrize(
    "k",
    [
        key("S03", "IT", 2116, 2117, 198),
        key("S02", "L", 718, 719, 0, "spread"),
        key("S08", "IT", 1469, 1469, 500, rotation=2),
    ],
)
def test_dual(k):
    from specsim.priced_replay import replay
    from experiments.E018.reference import verify

    raw, x = trial(k)
    assert verify(k, raw) == replay(raw["events"]) == x


@pytest.mark.parametrize(
    "kind",
    [
        "d_exec",
        "quote",
        "tau",
        "paid",
        "margin",
        "runner",
        "source",
        "shape",
        "order",
        "start",
        "auth",
        "register",
        "target",
    ],
)
def test_mutate(kind):
    from specsim.priced_replay import replay
    from experiments.E018.reference import verify

    k = key("S01", "IT", 1469, 1994, 500, rotation=2)
    raw, _ = trial(k)
    log = raw["events"]
    h = log[0]
    select = next(x for x in log if x["event"] == "select")
    first = next(x for x in log if x["event"] == "start" and x["stage"] == "D1")
    if kind == "d_exec":
        h["terms"]["d_exec"] = 1469
    if kind == "quote":
        select["quoted"], select["paid"] = select["paid"], select["quoted"]
    if kind == "tau":
        select["winner"]["T"] += 500
    if kind == "paid":
        first["charged"] += 1
    if kind == "margin":
        select["margin"] += 1
    if kind == "runner":
        select["runner"] = None
    if kind == "source":
        first["bindings"][0][1] = "other"
    if kind == "shape":
        first["bindings"][0][2][0] += 1
    if kind == "order":
        first["bindings"].reverse()
    if kind == "start":
        first["duration_us"] += 1
    if kind == "auth":
        h["authorization"] = "fake"
    if kind == "target":
        next(x for x in log if x["event"] == "target_read")["token"] = "z"
    if kind == "register":
        raw["registrations"].pop()
    with pytest.raises(ValueError):
        verify(k, raw)
    if kind != "register":
        with pytest.raises(ValueError):
            replay(log)


def test_same_tick():
    from specsim.priced_replay import replay

    for a, b, raw in hand():
        assert replay(raw["events"])["ticks"] == b
        if a == 11847:
            ev = next(x for x in raw["events"] if x["event"] == "arrival" and x["request_id"] == "q")
            ev["t_us"] += 1
            with pytest.raises(ValueError):
                replay(raw["events"])


def test_one_tick():
    from experiments.E018.reference import verify

    w = work()
    t = prices(expand(DATA / "cpu.gz"))[18001]["ticks"]
    k = w["copies"]["S01-V"]
    alter = dict(t)
    alter[k] += 1

    def run(f, table):
        return trial(key(f, "IT", 1994, 1994, 0, mode="18001_R"), table)[0]

    a, b = run("S01", t), run("S01", alter)

    def release(x):
        return next(e["t_us"] for e in x["events"] if e["event"] == "release")

    assert release(b) == release(a) + 1
    assert run("S02", t) == run("S02", alter)
    with pytest.raises(ValueError):
        verify(key("S01", "IT", 1994, 1994, 0, mode="18001_R"), b, t)


@pytest.mark.parametrize("bad", ["missing", "fake", "path", "bound", "slack"])
def test_segments(bad):
    from experiments.E018.audit import certificate
    from experiments.E018.segments import scan

    a = scan()
    s = a["segments"][1]
    z = s["proof"]["S02-L"]
    if bad == "missing":
        a["segments"].pop()
    if bad == "fake":
        s["changes"][0][2] = "719"
    if bad == "path":
        z["path"][8][5].clear()
    if bad == "bound":
        s["hi"] -= 1
    if bad == "slack":
        z["deadlines"]["S02A/equal"]["planes"][0][0] += 1
    with pytest.raises(ValueError):
        certificate(a)


@pytest.mark.parametrize("bad", ["block", "rep", "missing", "shuffle", "answer", "forward", "reorder"])
def test_cpu(bad):
    from experiments.E018.audit import clock

    d = expand(DATA / "cpu.gz")
    p = prices(d)
    x = d["records"][0]
    if bad == "rep":
        x["rep"] = 1
    if bad == "block":
        x["block"] += 1
    if bad == "missing":
        d["records"].pop()
    if bad == "shuffle":
        x["at"] = d["records"][1]["at"]
    if bad == "answer":
        x["answer"] = "other"
    if bad == "forward":
        x["ns"]["forward"] = x["ns"]["total"]
    if bad == "reorder":
        d["records"].reverse()
        clock(work(), d, p)
        return
    with pytest.raises(ValueError):
        clock(work(), d, p)


@pytest.mark.parametrize("bad", ["sign", "id", "loss", "missing", "ok"])
def test_pairs(bad):
    from experiments.E018.audit import pairs
    from experiments.E018.matrix import compare

    cases = {}
    for r in ["IT", "L"]:
        for f in ["S01", "S02"]:
            k = key(f, r, 1994, 1994, 0)
            cases[label(k)] = trial(k)[1]
    table = []
    for f in ["S01", "S02"]:
        x, y = [label(key(f, r, 1994, 1994, 0)) for r in ["IT", "L"]]
        table.append([x, y, *compare(cases[x], cases[y])])
    wanted = [t[:2] for t in table]
    if bad == "sign":
        table[0][0:2] = table[0][1::-1]
    if bad == "id":
        table[0][3]["S01A"], table[0][3]["S01C"] = table[0][3]["S01C"], table[0][3]["S01A"]
    if bad == "loss":
        table[0][2][0] *= -1
    if bad == "missing":
        table.pop()
    if bad == "ok":
        pairs(cases, wanted, table[::-1])
        return
    with pytest.raises(ValueError):
        pairs(cases, wanted, table)


def test_failure(tmp_path):
    from experiments.E018.release import publish

    dest = tmp_path / "new"

    def fail(out):
        (out / "x").write_text("partial")
        raise ValueError("no")

    with pytest.raises(ValueError):
        publish(dest, fail)
    assert not dest.exists()
    dest.mkdir()
    with pytest.raises(FileExistsError):
        publish(dest, fail)
