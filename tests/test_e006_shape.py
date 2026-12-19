import pytest

from e006_probe import b1
from specsim.batches import simulate
from specsim.batch_stats import replay


def run(rate, budget=6):
    order = []
    events = simulate(b1()["requests"], m=2, v=rate, selector="round_robin",
                      batch_budget=budget, registrations=order)
    return events, order


def starts(events):
    return [e for e in events if e["event"] == "start" and e["stage"] == "V"]


@pytest.mark.parametrize("rate,p,method,bucket,fees,end", [
    ({"kind": "fixed"}, 6, "fixed", None, [5, 0, 0], 14),
    ({"kind": "exact"}, 6, "exact", None, [1, 12, 0], 22),
    ({"kind": "bucket"}, 8, "bucket", 8, [1, 16, 0], 26),
    ({"kind": "bucket", "buckets": [1, 2, 4]}, 6, "exact", None, [1, 12, 3], 25),
])
def test_real_clock_and_source(rate, p, method, bucket, fees, end):
    events, order = run(rate)
    works, steps, requests, total = replay(events)
    first, tail = starts(events)
    tariff = events[0]["costs"]["V"]
    assert tariff["version"] == 1 and tariff["unit"] == "us"
    shape = first["execution"]
    assert shape == dict(n=2, member_rows=[3, 3], L=6, P=p, H=p-6, method=method, bucket=bucket,
                         fallback=bool(fees[-1]), base_us=fees[0], rows_us=fees[1],
                         penalty_us=fees[2], duration_us=sum(fees), tariff=tariff)
    assert tail["execution"]["L"] == tail["execution"]["P"] == 2
    assert [i["rows"] for i in first["inputs"]] == [3, 3]
    assert [i["paths"] for i in first["inputs"]] == [["a", "ab"], ["u", "uv"]]
    assert [(r["stage"], r["t_us"]) for r in order] == [
        ("D", 0), ("V", 2), ("D", end-7), ("V", end-5)]
    assert [s["sync_us"] for s in steps] == [end-7, end]
    assert [r["stop_us"] for r in requests] == [end, end]
    assert len(works) == len(order) == 4
    assert total["rows"] == total["output_tokens"] == 8 and total["V_busy_us"] == end-4
    reads = [e for e in events if e["event"] == "target_read"]
    assert len(reads) == 8
    for read in reads:
        release = next(e for e in events if e["work_id"] == read["work_id"] and e["event"] == "release")
        assert read["seq"] > release["seq"] and read["t_us"] == release["t_us"]
    fixed = run(5)[0]
    def logical(stream):
        return [{k: v for k, v in e.items() if k not in ("t_us", "duration_us", "execution")}
                for e in stream if e["event"] in ("select", "start", "verdict", "commit", "retire")]
    assert logical(events) == logical(fixed)


@pytest.mark.parametrize("budget,p,h", [(4, 4, 0), (5, 8, 3)])
def test_one_more_row(budget, p, h):
    event = starts(run({"kind": "bucket"}, budget)[0])[0]
    assert (event["rows"], event["execution"]["P"], event["execution"]["H"]) == (budget, p, h)
    assert event["duration_us"] == 1 + 2*p


def test_ar_no_sd_budget_and_custom_fallback_fee():
    specs = [dict(id=c, limit=1, private_target=c) for c in "ABC"]
    ev = simulate(specs, m=3, mode="ar_single",
                  v=dict(kind="bucket", buckets=[1, 2], a=4, b=3, fallback_us=7))
    shape = starts(ev)[0]["execution"]
    assert shape["fallback"] and shape["member_rows"] == [1, 1, 1]
    assert shape["L"] == shape["P"] == 3 and shape["H"] == 0
    assert replay(ev)[3]["drain_us"] == shape["duration_us"] == 20


@pytest.mark.parametrize("rate", [
    {}, {"kind": "absent"}, {"kind": "exact", "a": True}, {"kind": "exact", "b": 2.0},
    {"kind": "exact", "a": 0, "b": 0}, {"kind": "fixed", "us": False},
    {"kind": "fixed", "us": 0}, {"kind": "bucket", "b": -1}, {"kind": "bucket", "a": -1},
    {"kind": "bucket", "fallback_us": True}, {"kind": "bucket", "fallback_us": -1},
    {"kind": "bucket", "version": True}, {"kind": "fixed", "a": 1}, {"kind": "exact", "unit": "ms"},
    *[{"kind": "bucket", "buckets": value} for value in
      ([], [0], [1, 1], [3, 2], [True], [2.0], [1, -1], "2", None)],
])
def test_malformed_rate_fails_before_resources(rate):
    registrations = []
    with pytest.raises(ValueError):
        simulate(b1()["requests"], m=2, v=rate, registrations=registrations)
    assert not registrations
