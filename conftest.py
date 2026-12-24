"""Run E023's release-only Git range assertion in its actual frozen checkout."""

import subprocess
import pytest


@pytest.fixture(autouse=True)
def historical_checkout(request):
    if request.node.nodeid != "tests/test_e023_d.py::test_bound_git":
        return
    from experiments.E024.strict import BASE, BASE_TREE

    # In addition to the original test, forbid any change to historical paths here.
    subprocess.run(
        [
            "git",
            "diff",
            "--exit-code",
            BASE,
            "--",
            ".",
            ":!conftest.py",
            ":!experiments/E024",
            ":!results/E024",
            ":!tests/test_e024_*.py",
            ":!docs/tasks/SpecSim-E024.md",
            ":!docs/design/E024*.md",
            ":!reports/E024.md",
        ],
        check=True,
    )
    path = request.getfixturevalue("tmp_path") / "E023"
    subprocess.run(["git", "clone", "--local", "-q", "--no-checkout", ".", path], check=True)
    subprocess.run(["git", "switch", "-q", "--detach", BASE], cwd=path, check=True)
    assert (
        subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=path, text=True).strip()
        == BASE_TREE
    )
    request.getfixturevalue("monkeypatch").chdir(path)
