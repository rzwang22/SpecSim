from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path("experiments/E008-R1").resolve()))
from crossings import ALLOWED, REJECTED, crossing


@pytest.mark.parametrize("name", ALLOWED + REJECTED)
def test_boundary_dependencies(name):
    row = crossing(name)
    assert row["moved"]
    if name in ALLOWED:
        assert row["audit"] == row["replay"] == "ok", row
        assert row["different_tables"] == []
    else:
        for side in ("audit", "replay"):
            assert row[side] != "ok", row
            assert "seq" in row[side] and row["case"] in row[side]
