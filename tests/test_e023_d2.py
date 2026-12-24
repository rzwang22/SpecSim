"""The transactional CLI must reproduce the archived indentation as well as the fields."""

from experiments.E023 import release
from experiments.E023.integrity import publish
from experiments.E013.work import dump
import pytest


@pytest.mark.parametrize(
    "result",
    [
        dict(status="complete", nested=[1, None, "Ω"]),
        dict(status="complete", duration="1/16"),
        dict(status="complete", rows=[]),
    ],
)
def test_bytes(tmp_path, monkeypatch, result):
    def build(p):
        dump(p / "summary.json", result)
        return result

    def transaction(folder, out, check, formal):
        return publish(out, build, lambda p: None)

    monkeypatch.setattr(release.post, "post", transaction)
    reference = tmp_path / "summary.json"
    dump(reference, result)
    release.finish(tmp_path, tmp_path / "out")
    assert (tmp_path / "out/summary.json").read_bytes() == reference.read_bytes()
