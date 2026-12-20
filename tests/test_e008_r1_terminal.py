from pathlib import Path
import sys

sys.path.insert(0, str(Path("experiments/E008-R1").resolve()))
from terminal import terminal


def test_commit_before_another_members_accept():
    result = terminal(False)
    assert result["replay"] == result["audit"] == "ok"
    assert result["different_tables"] == []


def test_do_not_exchange_abort_cleanup_with_boundary_arrival():
    result = terminal(True)
    assert result["replay"] != "ok" and result["audit"] != "ok"
