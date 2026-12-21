import pytest
from itertools import permutations
from experiments.E016.probe import audit, inject, MUT, sample, arguments, run


@pytest.mark.parametrize("i", [0, 1])
@pytest.mark.parametrize("p", list(permutations(range(4))))
def test_pending(i, p):
    v = inject(p)
    if p.index(0) < p.index(1) and p.index(2) < p.index(3):
        assert audit(v, i) == audit(sample(), i)
    else:
        with pytest.raises(ValueError):
            audit(v, i)


@pytest.mark.parametrize("i", [0, 1])
@pytest.mark.parametrize("n", range(len(MUT)))
def test_bad(n, i):
    with pytest.raises(ValueError):
        audit(inject(mutation=n), i)


@pytest.mark.parametrize("i", [0, 1])
@pytest.mark.parametrize("kind", "dup missing prepare select cross absent".split())
def test_dependencies(i, kind):
    x = inject()
    e = x["events"]
    if kind == "dup":
        e[40] = dict(e[38])
    if kind == "missing":
        e.pop(40)
    if kind == "prepare":
        e[46], e[47] = e[47], e[46]
    if kind == "select":
        e[47], e[48] = e[48], e[47]
    if kind == "cross":
        e.insert(45, e.pop(41))
    if kind == "absent":
        del e[27]["branch_id"]
    for j, v in enumerate(e, 1):
        v["seq"] = j
    if kind == "cross":
        assert audit(x, i) == audit(sample(), i)
    else:
        with pytest.raises(ValueError):
            audit(x, i)


@pytest.mark.parametrize("c", [[], {}, False, 0, ""])
def test_empty(c, tmp_path, monkeypatch):
    from specsim.engine import Engine

    monkeypatch.setattr(Engine, "run", lambda *a: pytest.fail("registered"))
    with pytest.raises(ValueError):
        run(arguments("probe", "S01", 3000, rule="S"), tmp_path, c)
    assert not list(tmp_path.iterdir())


def test_omit():
    args = arguments("probe", "S01", 3000, rule="S")
    assert run(args) == run(args, controls=None)
    v, _ = run(
        args, controls=[dict(step=1, stage="tree", members=["S01A", "S01B"], roots=["", ""], action=[])]
    )
    assert len([e for e in v["events"] if e["event"] == "receipt"]) == 1
    assert next(e for e in v["events"] if e["event"] == "select")["picks"] == []


@pytest.mark.parametrize("i", [0, 1])
@pytest.mark.parametrize("n", range(17))
def test_diagnostic(n, i):
    x = inject(mutation=n)
    with pytest.raises(ValueError) as exc:
        audit(x, i)
    assert all(s in str(exc.value) for s in (x["events"][0]["case_id"], "step", "seq"))


@pytest.mark.parametrize("t", [1022, 1023, 1024])
def test_arrival_boundary(t):
    from experiments.E015.reference import verify
    from specsim.route_replay import replay

    k = (0, 3000, "equal", "S02", t, "alternate")
    args = arguments("online/" + "-".join(map(str, k)), "S02", 3000, t, rule="alternate")
    x, _ = run(args)
    verify(k, 0, x)
    assert replay(x["events"])["registrations"] == x["registrations"]
    for e in x["events"]:
        if e["event"] in ("arrival", "enqueue") and e["t_us"] == 6000:
            e["step"] -= 1
    with pytest.raises(ValueError):
        verify(k, 0, x)
    with pytest.raises(ValueError):
        replay(x["events"])


def test_idle_step():
    from specsim.route_replay import replay
    from experiments.E015.wire import inspect

    a = arguments("idle", "S01", 3000, rule="A")
    a["requests"] = [dict(x, limit=1, arrival_us=i * 20000) for i, x in enumerate(a["requests"])]
    x, _ = run(a)
    inspect(x["events"], "idle")
    assert replay(x["events"])["registrations"] == x["registrations"]
    for e in x["events"]:
        if e["event"] in ("arrival", "enqueue") and e["t_us"] == 20000:
            e["step"] = 0
    with pytest.raises(ValueError):
        inspect(x["events"], "idle")
    with pytest.raises(ValueError):
        replay(x["events"])
