"""E007 A0: transport tokens losslessly, and distinguish static vs dynamic ledgers."""
import csv
import json

import pytest

from experiments.E005 import check as check5
from experiments.E006 import check as check6
from specsim import e005, e006
from specsim.batches import simulate
from specsim.batch_stats import replay
from specsim.shape_tables import tables


@pytest.mark.parametrize("runner,oracle", [(e005, check5), (e006, check6)], ids=["e005", "e006"])
@pytest.mark.parametrize("text", ['回\r车', '甲\r\n"乙', '雪\n"☃'])
def test_token_roundtrip(tmp_path, runner, oracle, text):
    paths = [text[:i] for i in range(1, len(text)+1)]
    spec = dict(id="R", limit=len(text), method="tree", depth=len(text), private_target=text,
                drafts={"": paths}, scores={"": [[p, 900] for p in paths]})
    controls = (dict(batch_budget=8) if runner is e005 else
                dict(models=[dict(id="fixed", kind="fixed")], budgets=[8]))
    case = dict(id="roundtrip", requests=[spec], policies=["global"], **controls)
    config, out = tmp_path / "file.json", tmp_path / "run"
    config.write_text(json.dumps(dict(cases=[case]), ensure_ascii=False), encoding="utf-8")
    runner.run(config, out)
    runner.rebuild(out / "events.jsonl", tmp_path / "copy")
    for path in out.glob("*.csv"):
        assert path.read_bytes() == (tmp_path / "copy" / path.name).read_bytes()
    with (out / "requests.csv").open(encoding="utf-8", newline="") as f:
        assert [r["output"] for r in csv.DictReader(f)] == [text, text]
    with (out / "candidates.csv").open(encoding="utf-8", newline="") as f:
        assert [r["token"] for r in csv.DictReader(f)] == list(text)
    oracle.check(config, out)


def test_static_priced_single_has_four_tables_without_budget():
    spec = dict(id="M", limit=2, private_target="ab", drafts={"": "a"})
    stream = simulate([spec], v=dict(kind="bucket"))
    works, steps, requests, summary = replay(stream)
    assert (len(works), len(steps), requests[0]["output"], summary["drain_us"]) == (2, 1, "ab", 7)
    with pytest.raises(ValueError, match="batch_budget.*policy"):
        tables(stream)
    spec["scores"] = {"": [["a", 700]]}
    for controls in (dict(mode="ar_single"), dict(batch_budget=2, selector="global")):
        assert len(tables(simulate([spec], v=dict(kind="bucket"), **controls))) == 6
