from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path("experiments/E008-R1").resolve()))
from mutations import B, CONTROLS, edit, probe


@pytest.mark.parametrize("case", CONTROLS)
def test_sealed_legal_source(case):
    row = probe(case)
    assert row["audit"] == row["replay"] == "ok"
    assert not row["different_tables"]


@pytest.mark.parametrize("change", B)
def test_isolated_resealed_change(change):
    row = probe(B[change], lambda rows: edit(rows, change))
    for side in ["audit", "replay"]:
        reason = row[side]
        assert reason != "ok", (change, side)
        assert row["case"] in reason
        assert "seq" in reason or "step" in reason
        assert "request" in reason or "work" in reason
        assert "manifest" not in reason and "KeyError" not in reason
