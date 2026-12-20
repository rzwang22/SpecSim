"""A surviving member commits before it is swept by the scenario-wide abort."""

import json
from io import StringIO
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from pathlib import Path

from mutations import before, evaluate, first, run, source


def terminal(early_stop):
    def edit(rows):
        before(rows, [first(rows, "commit", request_id="Q")], first(rows, "accept", request_id="R"))
        if early_stop:
            before(rows, [first(rows, "stop", request_id="Q")], first(rows, "arrival", request_id="T"))

    with TemporaryDirectory() as directory:
        root = Path(directory)
        cfg, original = root / "input", root / "original"
        c = source("targetgap")
        c["requests"][1]["limit"] = 2
        cfg.write_text(json.dumps({"cases": [c]}))
        with redirect_stdout(StringIO()):
            run(cfg, original)
        return dict(early_stop=early_stop, **evaluate(root, cfg, original, edit))


if __name__ == "__main__":
    for early in False, True:
        print(json.dumps(terminal(early), sort_keys=True))
