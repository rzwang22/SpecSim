import hashlib
import json
from pathlib import Path
import pytest


def test_frozen():
    p = json.loads(Path("experiments/E012/plan.json").read_bytes())
    for line in Path("results/E012/plan.sha256").read_text().splitlines():
        digest, name = line.split()
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest
    rows = [s for s in Path("docs/tasks/SpecSim-E012.md").read_text().splitlines() if s.startswith("| S0")]
    assert list(p["prompts"].values()) == [x.strip() for s in rows for x in s.split("|")[2:6]]
    assert list(p["prompts"]) == [f"S{i:02}{c}" for i in range(1, 9) for c in "ABCD"]


def test_all():
    from experiments.E012.codec import pack, unpack
    x = list(range(50277))
    s = pack(x)
    assert len(set(s)) == len(s) == len(x)
    assert unpack(s) == x and s[0] == "␃" and ord(s[-1]) == 0xf0000 + 50276
    assert list(s) == sorted(s) and pack([]) == ""
    assert s == pack(x[:10]) + pack(x[10:])


@pytest.mark.parametrize("bad", [True, False, -1, 50277, 50303, 2.0, "1", None])
def test_illegal(bad):
    from experiments.E012.codec import pack
    with pytest.raises(ValueError):
        pack([bad])


@pytest.mark.parametrize("text", [" ", "\n", "☃", "\x00", "�", chr(0xf0000), chr(0xf0000+50277)])
def test_reverse(text):
    from experiments.E012.codec import unpack
    with pytest.raises(ValueError):
        unpack(text)


def test_mask():
    from experiments.E012.capture import top
    row = [1.] * 50304
    row[50277] = 999.
    row[2] = row[50276] = 3.
    t = top(row, 2)
    assert [v["id"] for v in t["edges"]] == [2, 50276]
    assert t["raw"] == [50277, 2] and t["margin"] == 0.
    assert 0 < t["edges"][0]["p"] < 0.001
    with pytest.raises(ValueError):
        top(row[:-1], 1)


def test_identity():
    from experiments.E012.codec import bind
    a = bind("A", " ", [1, 23], {"m": "a"})
    assert len({a, bind("A", " ", [12, 3], {"m": "a"}), bind("B", " ", [1, 23], {"m": "a"}),
                bind("A", " ", [1, 23], {"m": "b"})}) == 4
