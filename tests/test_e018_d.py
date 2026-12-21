import pytest
from copy import deepcopy
from experiments.E018.matrix import trial, key, hand, label
from experiments.E018.bench import work, prices, DATA
from experiments.E018.snapshot import expand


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


def test_same_shape_is_not_a_key():
    from collections import defaultdict
    from specsim.priced import Uncovered

    w = work()
    groups = defaultdict(set)
    for k, (_, s, rows) in w["keys"].items():
        groups[s, len(rows), max(len(x) + len(p) for x, p in rows)].add(k)
    assert max(map(len, groups.values())) > 1
    table = {sorted(vals)[0]: 1 for vals in groups.values()}
    with pytest.raises(Uncovered):
        trial(key("S01", "IT", 1994, 1994, 0, mode="18001_R"), table)


def test_conflict():
    from specsim.priced_replay import replay

    t = prices(expand(DATA / "cpu.gz"))[18001]["ticks"]
    ledger = {}
    for arm in ("L", "IT"):
        raw, _ = trial(key("S02", arm, 1994, 1994, 0, mode="18001_R"), t)
        replay(raw["events"], ledger)
    wrong = {k: v + 1 for k, v in t.items()}
    raw, _ = trial(key("S02", "L", 1994, 1994, 0, mode="18001_R"), wrong)
    with pytest.raises(ValueError):
        replay(raw["events"], ledger)


def test_cross_input_and_tie():
    from experiments.E018.options import options
    from experiments.E018.reference import verify

    assert options({"a": ("", 7, {"a": 100, "c": 100, "b": 100})}, 1994)[0]["ids"] == [
        ["a", "a"],
        ["a", "b"],
    ]
    k = key("S01", "L", 1994, 1994, 0)
    raw, x = trial(k)
    log = raw["events"]
    i = next(i for i, e in enumerate(log) if e["event"] == "pending")
    log[i], log[i + 1] = dict(log[i + 1], seq=i + 1), dict(log[i], seq=i + 2)
    assert verify(k, raw) == x


def test_loss_of_block():
    from experiments.E018.ledger import direction

    with pytest.raises(ValueError):
        direction([-1, -2])
    assert direction([-1, -2, 1]) == "不确定"


def test_lost_repetition():
    from experiments.E018.cost import signed

    a = dict(key="X")
    n, z = signed([a, a, a], [a], {"X": ("V", 8)})
    assert n == 1 and z == [["X", 2, "V", 8]]


def test_corrupt_answer_rehashed():
    from experiments.E018.audit import clock
    from experiments.E018.legacy import digest

    d = expand(DATA / "cpu.gz")
    p = prices(d)
    w = work()
    rec = next(x for x in d["records"] if x["name"] == w["copies"]["S01-D1"])
    fake = deepcopy(d["answers"][rec["answer"]])
    fake["winner"]["N"] += 1
    d["answers"][digest(fake)] = fake
    rec["answer"] = digest(fake)
    with pytest.raises(ValueError):
        clock(w, d, p)


def test_reschedule_keeps_quote():
    t = prices(expand(DATA / "cpu.gz"))[18001]["ticks"]
    k = key("S02", "L", 718, 718, 0, mode="18001_R")
    w = work()

    # 718 path not necessarily covered by the main-price manifest
    def select(raw):
        return [x["winner"] for x in raw["events"] if x["event"] == "select"]

    p = trial(k[:-1] + ("P",))[0]
    for e in p["events"]:
        if e["event"] == "start":
            t[e["physical_key"]] = 99999
    a = trial(k, t)[0]
    assert select(a) == select(p)
    assert a["events"][-1]["t_us"] != p["events"][-1]["t_us"]
    assert work() == w


def test_repeated_late_arrival():
    from specsim.priced_replay import replay
    from experiments.E018.inputs import config
    from specsim.priced import execute

    kw = config("S01", "L", 1994, 1994, 0)
    kw["requests"][2]["arrival_us"] = 1994
    x = execute(**kw)
    assert replay(x["events"])["people"]["S01C"]["arrival"] == 1994
