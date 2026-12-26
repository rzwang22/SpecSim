"""Run E023's release-only Git range assertion in its actual frozen checkout."""

import subprocess
import pytest


@pytest.fixture(autouse=True)
def historical_checkout(request):
    if request.node.nodeid != "tests/test_e023_d.py::test_bound_git":
        return
    from experiments.E024.strict import BASE, BASE_TREE

    from experiments.E025.checkout import clone, scope

    scope()
    path = request.getfixturevalue("tmp_path") / "E023"
    clone(".", path, BASE)
    assert (
        subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=path, text=True).strip()
        == BASE_TREE
    )
    request.getfixturevalue("monkeypatch").chdir(path)
