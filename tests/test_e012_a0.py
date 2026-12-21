import csv
import json
import pytest
from experiments.E012.boundary import probe, rows
from experiments.E011.check import check
from test_e011_d import both
from test_e009_d import seal
from specsim.e011 import run


def execute(tmp, name):
    cfg, out = tmp / "cfg", tmp / "out"
    cfg.write_text(json.dumps(probe(name)))
    run(cfg, out)
    return cfg, out


@pytest.mark.parametrize("name", ["empty", "zero", "zero_late", "miss", "joint", "mixed",
                                  "partial", "subset", "gap", "multi"])
def test_cells(tmp_path, name):
    cfg, out = execute(tmp_path, name)
    valid = name in ("miss", "joint", "mixed", "multi")
    if name in ("empty", "zero", "zero_late"):
        assert {x["drain_us"] for x in rows(out, "runs")} == {"64" if name == "zero_late" else "0"}
        assert {x["valid_n"] for x in rows(out, "pairs")} == {"0"}
    records = rows(out)
    assert len(records) == (2 if name == "multi" else 1)
    for row in records:
        assert row["valid_n"] == str(int(valid))
        if not valid:
            assert all(not row[k] for k in ("I", "rescued", "lost", "fill_rescued", "fill_lost"))
        if name in ("miss", "empty", "zero", "zero_late"):
            assert all(row[k] == "0" for k in ("fill_eff", "fill_tree", "deadline_eff", "deadline_tree"))
        if name in ("miss", "joint"):
            assert row["I"] == ("0" if name == "miss" else "2")
    both(tmp_path, cfg, out)


@pytest.mark.parametrize("key,alter", [("I", "0"), ("valid_n", "0"), ("rescued", "[]"), ("lost", '["B"]')])
def test_resealed(tmp_path, key, alter):
    cfg, out = execute(tmp_path, "joint")
    rec = rows(out)[0]
    rec[key] = alter
    with (out / "interaction.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rec))
        w.writeheader()
        w.writerow(rec)
    seal(out, "interaction.csv")
    with pytest.raises(ValueError, match="interaction"):
        check(cfg, out)
