"""C. Observe actual process creation, price queries and private reads."""
from collections.abc import Mapping
import json
from pathlib import Path

import pytest
from simpy.events import Process, Timeout

from e005_reference import Tree
from specsim.batches import BatchController, simulate
from specsim.pricing import Prices


MAIN = json.loads(Path("experiments/E007/cases.json").read_bytes())["cases"][0]["requests"]
PARAMS = dict(selector="efficiency", m=2, batch_budget=6, v=dict(kind="bucket"), x=1, y=1)


def test_all_quotes_share_one_physical_dispatch_per_stage(monkeypatch):
    plain = simulate(MAIN, **PARAMS)
    events, jobs, processes, delays, charges, queries = [], [], [], [], [], []
    process, timeout = Process.__init__, Timeout.__init__
    latency, quote = BatchController.latency, Prices.quote

    def start(self, env, generator):
        processes.append(self)
        process(self, env, generator)

    def sleep(self, env, delay, value=None):
        delays.append((env.active_process, env.now, delay))
        timeout(self, env, delay, value)

    def debit(controller, work):
        duration = latency(controller, work)
        charges.append((work.id, controller.engine.env.now, duration))
        return duration

    def repeat(prices, rows):
        # Recompute each available shape 31 extra times during a real decision.
        assert events[-1]["event"] == "prepared"
        queries.append((events[-1]["t_us"], rows))
        result = quote(prices, rows)
        for _ in range(31):
            assert quote(prices, rows) == result
        return result

    monkeypatch.setattr(Process, "__init__", start)
    monkeypatch.setattr(Timeout, "__init__", sleep)
    monkeypatch.setattr(BatchController, "latency", debit)
    monkeypatch.setattr(Prices, "quote", repeat)
    simulate(MAIN, **PARAMS, registrations=jobs, events=events)
    assert events == plain
    assert queries == [(2, (1, 1)), (2, (2, 1)), (2, (2, 2)), (2, (3, 2)), (2, (3, 3)),
                       (15, (1, 1))]
    assert len({p.env for p in processes}) == 1
    assert all(p.processed for p in processes)
    assert [p.value for p in processes] == [j["work_id"] for j in jobs]
    assert [p for p, _, _ in delays] == processes
    assert charges == [(p.value, t, d) for p, t, d in delays]
    assert [(j["stage"], j["t_us"]) for j in jobs] == list(zip("DXVYDXVY", [0, 2, 3, 12, 13, 15, 16, 21]))
    assert [d for p, _, d in delays] == [2, 1, 9, 1, 2, 1, 5, 1]
    assert [(e["work_id"], e["t_us"]) for e in events if e["event"] == "release"] == [
        (key, t+d) for key, t, d in charges]

    selections = [e for e in events if e["event"] == "select"]
    verifies = [e for e in events if e["stage"] == "V" and e["event"] == "start"]
    assert [[i["paths"] for i in v["inputs"]] for v in verifies] == [[["a"], ["u"]], [[], []]]
    for s, v in zip(selections, verifies, strict=True):
        plan = s["analysis"]
        selected = plan["quotes"][plan["chosen"]]
        assert selected["V_us"] == v["duration_us"]
        assert selected["L"] == v["rows"] == s["rows"]
        for item in v["inputs"]:
            own = [p for p in s["picks"] if p["request_id"] == item["request_id"]]
            assert item["selected"] == [p["node_id"] for p in own]
            assert item["producer"] == s["producer"]
    assert [e["t_us"] for e in events if e["event"] == "sync"] == [13, 22]


def guarded(target):
    events, jobs, accesses = [], [], []

    class Private(str):
        def __len__(self):
            pytest.fail("private length read")

        def __getitem__(self, position):
            assert position.stop == position.start + 1
            token = super().__getitem__(position)
            accesses.append(("target", events[-1]["t_us"], position.start, token))
            return token

    class Table(Mapping):
        def __init__(self, field):
            self.field = field

        def __iter__(self):
            pytest.fail("inspected unreleased roots")

        def __len__(self):
            pytest.fail("inspected future table size")

        def __contains__(self, root):
            assert events[-1]["event"] == "release" and events[-1]["stage"] == "D"
            return root in MAIN[0][self.field]

        def __getitem__(self, root):
            assert events[-1]["event"] == "release" and events[-1]["stage"] == "D"
            accesses.append((self.field, events[-1]["t_us"], root))
            return MAIN[0][self.field][root]

    request = dict(MAIN[0], private_target=Private(target), drafts=Table("drafts"), scores=Table("scores"))
    simulate([request, MAIN[1]], **PARAMS, registrations=jobs, events=events)
    assert accesses == [
        ("drafts", 2, ""), ("scores", 2, ""), ("target", 12, 0, "a"),
        ("target", 12, 1, target[1]), ("drafts", 15, target[:2]), ("scores", 15, target[:2]),
        ("target", 21, 2, "c")]
    return events, jobs


def test_only_reads_committed_root_and_changes_after_private_read():
    left, jobs = guarded("abc")
    right, changed = guarded("axc")
    i = next(i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1])
    assert jobs == changed
    assert left[:i] == right[:i]
    assert [(e["event"], e["t_us"], e["offset"], e["token"]) for e in (left[i], right[i])] == [
        ("target_read", 12, 1, "b"), ("target_read", 12, 1, "x")]
    for stream, root in ((left, "ab"), (right, "ax")):
        d = next(e for e in stream if e["step"] == 2 and e["event"] == "start")
        assert (d["stage"], d["t_us"], d["inputs"][0]["prefix"]) == ("D", 13, root)


@pytest.mark.parametrize("n,budget,score,rate,k,end", [
    (10, 10, 550, dict(kind="exact"), 0, 46),
    (64, 96, 550, dict(kind="exact"), 0, 262),
    (64, 96, 550, dict(kind="fixed"), 32, 14),
    # 79840/163 at the 80-row boundary beats 64000/131 and 95680/259.
    (64, 96, 990, dict(kind="bucket", buckets=[64, 80, 128]), 16, 294),
])
def test_scale_decisions_and_input_reference(monkeypatch, n, budget, score, rate, k, end):
    def forbidden(tree):
        pytest.fail("large-batch oracle attempted joint subset enumeration")

    monkeypatch.setattr(Tree, "subsets", forbidden)
    specs = [dict(id=f"r{i}", method="tree", limit=2, budget=3, private_target="ac",
                  drafts={"": ["b", "a"], "a": []},
                  scores={"": [["b", 1000-score], ["a", score]], "a": []}) for i in range(n)]
    stream = simulate(specs, selector="efficiency", m=n, batch_budget=budget, v=rate)
    first, last = [e for e in stream if e["event"] == "select"]
    assert [p["request_id"] for p in first["picks"]] == [f"r{i}" for i in range(k)]
    assert first["idle"] == budget - n - k and last["rows"] == n-k
    assert [(s["analysis"]["chosen"], len(s["analysis"]["quotes"])) for s in (first, last)] == [
        (k, budget-n+1), (0, 1)]
    assert [e["execution"]["n"] for e in stream if "execution" in e] == [n, n-k]
    assert stream[-1]["covered"] and stream[-1]["t_us"] == end
    from experiments.E007.check import check_stream
    ref = check_stream(dict(m=n, requests=specs), "efficiency", budget, rate, stream)
    assert ref["records"]["analysis"] == [first["analysis"], last["analysis"]]
    assert ref["drain_us"] == end
