import io
import random
from zipfile import ZipFile
import pytest

from test_e011_b import small
from test_e011_d import sample, prepare, blocks, reseal, both, bad


@pytest.mark.parametrize("legal", [True, False])
def test_permutation(tmp_path, legal):
    cfg, out = prepare(tmp_path, sample("sib"))
    rows = blocks(out)
    log = rows[-1]
    i, j = [i for i, e in enumerate(log) if e["event"] == "pending" and e["path"] in ("ab", "ax")]
    assert i < j and log[i + 1]["path"] == "abc"
    if not legal:
        log[i], log[j] = log[j], log[i]
        bad(tmp_path, cfg, out, rows)
        return
    log.insert(i, log.pop(j))
    reseal(out, rows)
    both(tmp_path, cfg, out)


def test_remember_miss(tmp_path):
    data = sample("joint")
    c = data["cases"][0]
    c["budgets"] = [2]
    c["objectives"]["base"]["A"]["first_budget_us"] = 1
    cfg, out = prepare(tmp_path, data)
    rows = blocks(out)
    a = [e for e in rows[-1] if e["event"] == "select"][1]["analysis"]["members"][0]
    assert a["h"] is False
    a["h"] = True
    bad(tmp_path, cfg, out, rows)


@pytest.mark.parametrize("name", ["tree_rate", "tree_guard", "deadline_tree"])
def test_quote_order(name):
    from specsim.forest import select

    for i in range(120):
        v, p = small(i)
        assert select(name, v, p, reverse_quotes=True) == select(name, v, p)


def test_whole_example():
    from experiments.E011.pack_lite import bundle

    big = random.Random(430).randbytes(270000)
    keep = {"index.json": b"index"}
    sample = {"p.events.jsonl": b"p", "p.registrations.jsonl": b"k"}
    alt = {"q.events.jsonl": big, "q.registrations.jsonl": b"z"}
    content = bundle(keep, [sample, alt])
    assert len(content) <= 256 * 1024
    with ZipFile(io.BytesIO(content)) as z:
        assert set(z.namelist()) == {*sample, *keep, "SHA256SUMS"}
        assert z.read("p.events.jsonl") == b"p"
    assert alt["q.events.jsonl"] == big
    with pytest.raises(ValueError):
        bundle({"index.json": big + big}, [])
