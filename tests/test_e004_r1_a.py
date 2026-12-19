import pytest

from e004_r1_probe import pair
from specsim.batch_stats import replay
from specsim.batches import simulate


@pytest.mark.parametrize("mode,drain", [("single", 9), ("serial", 18), ("dual", 16), ("ar", 10)])
@pytest.mark.parametrize("form", [tuple, iter, pytest.param(lambda r: (x for x in r), id="generator")])
def test_same_ordered_requests(mode, drain, form):
    def run(items):
        order = []
        events = simulate(items, mode=mode, m=2, x=1, y=1, registrations=order)
        return events, order, replay(events)

    expected = run(pair())
    works, _, requests, total = expected[2]
    assert len(works) == len(expected[1]) > 0
    assert [(r["request_id"], r["output"]) for r in requests] == [("P", "p"), ("Q", "q")]
    assert total["requests"] == 2 and total["drain_us"] == drain
    assert run(form(pair())) == expected


def test_no_second_pass_or_partial_run():
    class Once:
        consumed = False

        def __iter__(self):
            assert not self.consumed
            self.consumed = True
            return iter(pair())

    assert simulate(Once()) == simulate(pair())


def test_interrupted_input_never_dispatches():
    def interrupted():
        yield pair()[0]
        raise RuntimeError("truncated stream")

    order = []
    with pytest.raises(RuntimeError, match="truncated stream"):
        simulate(interrupted(), registrations=order)
    assert order == []


def test_empty_stream_and_zero_allowance_are_distinct():
    empty = replay(simulate(iter(())))
    zero = replay(simulate(r | {"limit": 0} for r in pair()))
    assert empty[:3] == ([], [], [])
    assert zero[:2] == ([], [])
    assert [(r["request_id"], r["stop_reason"], r["admit_us"]) for r in zero[2]] == [
        ("P", "limit", None), ("Q", "limit", None)]
    assert empty[3]["drain_us"] == zero[3]["drain_us"] == 0
    with pytest.raises(ValueError):
        simulate(iter(()), d=0)


@pytest.mark.parametrize("bad", [dict(id="P"), dict(id=" "), dict(limit=-1),
                                 dict(private_target=None), dict(budget=0)])
def test_invalid_second_member_fails_before_dispatch(bad):
    p, q = pair()
    order = []
    with pytest.raises(ValueError):
        simulate(iter([p, q | bad]), registrations=order)
    assert order == []
