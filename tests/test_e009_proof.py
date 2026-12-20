import json
from itertools import groupby
import subprocess
import sys

import pytest
import simpy

from specsim.admission_metrics import project
from specsim.admission_plan import parse_plan, plans
from specsim.online import simulate
from test_e009_a import events, first, req
from test_e009_d import prepare, example, seal
from experiments.E009.check import check


def test_first_wrong_dispatch(tmp_path):
    from specsim.e009 import rebuild

    doc = example("c1", "split")
    cfg, out = prepare(tmp_path, doc)
    path = out / "events.jsonl"
    parts = [
        list(rows)
        for _, rows in groupby(map(json.loads, path.read_bytes().splitlines()), lambda e: e["case_id"])
    ]
    actual = simulate(**dict(first(), admission="fill", case_id=parts[-1][0]["case_id"]))
    actual[0]["admission"]["rule"] = "split"
    for d, valid in zip(events(actual, "decision"), events(parts[-1], "decision")):
        d.update(rule="split", offers=valid["offers"])
    second = events(actual, "decision")[1]
    assert second["a"] == 7 and second["offers"][6]["J"] < second["offers"][7]["J"]
    assert actual[: second["seq"] - 1] == parts[-1][: second["seq"] - 1]
    path.write_text("".join(json.dumps(e) + "\n" for e in parts[0] + actual))
    seal(out, path.name)
    with pytest.raises(ValueError, match=f"seq {second['seq']} .*a"):
        rebuild(path, tmp_path / "replay")
    with pytest.raises(ValueError, match=f"seq {second['seq']} .*decision 2.*admission"):
        check(cfg, out)


def test_real_clock(monkeypatch):
    new, reg = [], []
    init = simpy.Environment.__init__
    timeout = simpy.Environment.timeout

    def watch(self, *args, **kw):
        new.append(self)
        init(self, *args, **kw)

    def wake(self, delay, value=None):
        assert self is new[-1]
        if self.now + delay == 11:
            reg.append("D/V" if value is None else "external")
        return timeout(self, delay, value)

    monkeypatch.setattr(simpy.Environment, "__init__", watch)
    monkeypatch.setattr(simpy.Environment, "timeout", wake)
    trace = simulate(**first(), admission="split")
    assert len(new) == 1
    assert trace == simulate(**first(), admission="split", reverse=True)
    assert len(new) == 2 and reg == ["external"] * 7 + ["D/V"] * 2 + ["external"] * 7


@pytest.mark.parametrize("ar", [False, True])
def test_future_invariance(ar):
    base = first()
    base["requests"] = base["requests"][:2]
    if ar:
        del base["selector"], base["batch_budget"]
        base.update(mode="ar_single")
    prefix = None
    for future in [[], [req("F", 7, 1)], [dict(req("X", 8, 3), private_target="xyz"), req("Y", 9, 2)]]:
        rs = [dict(r, method="tree", drafts={"": [], "x": [], "xy": [], "z": []}) for r in future]
        log = simulate(**dict(base, requests=base["requests"] + rs), admission="split_guard")
        common = [e for e in log if e["t_us"] < 7]
        assert prefix is None or common == prefix
        prefix = common


def test_no_production_imports(tmp_path):
    cfg, out = prepare(tmp_path, example("c1", "split"))
    code = """import sys
from pathlib import Path
from specsim.e009 import rebuild
rebuild(Path(sys.argv[1]),Path(sys.argv[2]))
assert not set(sys.modules).intersection('simpy specsim.online specsim.engine specsim.policies specsim.selection specsim.progress specsim.prefix specsim.admission specsim.pricing specsim.shape'.split())
"""
    subprocess.run([sys.executable, "-S", "-c", code, out / "events.jsonl", tmp_path / "plain"], check=True)


def test_future_substitution(tmp_path):
    doc = example("gap", "split")
    cfg, out = prepare(tmp_path, doc)
    p = out / "arrivals.jsonl"
    records = list(map(json.loads, p.read_bytes().splitlines()))
    assert records[-1]["unarrived_ids"] == ["L"]
    records[-1]["unarrived_ids"] = ["outsider"]
    p.write_text("".join(json.dumps(e) + "\n" for e in records))
    seal(out, p.name)
    with pytest.raises(ValueError, match="arrivals"):
        check(cfg, out)


def test_uncovered_wait():
    plan = first()
    plan["requests"][0]["drafts"].pop("ab")
    log = simulate(**plan, admission="split")
    last = project(log)
    d = last["decisions"][-1]
    assert not d["comparable"] and d["error_us"] is None and d["observed_us"] == 2
    assert last["admission_requests"][-1]["deferred_us"] == 2
    assert last["admission_requests"][-1]["censored_wait_us"] == 2


def test_shortest_paths():
    from experiments.E009.optimal import solve
    from experiments.E009.generate import matrix
    from experiments.E009.bounds import validate

    for c in matrix()["c2"]["cases"]:
        for ar in (True, False):
            proof = solve(c, ar)
            validate(c, ar, proof)
            for change in [dict(minimum=proof["minimum"] + 1), dict(first=[]), dict(path=[9] * 4)]:
                with pytest.raises(ValueError):
                    validate(c, ar, dict(proof, **change))
