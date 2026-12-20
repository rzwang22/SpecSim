"""Additional handoffs, empty deltas and independent abort callbacks."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from mutations import before, evaluate, first, roots, run, source
from experiments.E008.fixtures import a1

ALLOWED = ("discard_other", "two_waiters")
REJECTED = (
    "vacant_slot", "recycled_slot", "empty_delta", "abort_vs_settle", "abort_vs_publish",
    "child_before_parent", "stop_before_discard", "discard_before_notice",
)


def crossing(name):
    case = source("draftgap")
    if name in ("vacant_slot", "recycled_slot"):
        case = a1()
    elif name in ("empty_delta", "abort_vs_settle", "two_waiters"):
        case = source("targetgap")
        if name == "abort_vs_settle":
            case["requests"].append(roots("U", 1, "u"))
    elif name == "abort_vs_publish":
        case["requests"] = case["requests"][:3]
    elif name == "child_before_parent":
        case = source("single")
        a = case["requests"][0]
        a.update(depth=2, drafts={"": ["a", "ab"]}, scores={"": [["a", 950], ["ab", 700]]})

    def move(rows):
        def item(kind, r, **kw):
            return first(rows, kind, request_id=r, **kw)

        if name == "vacant_slot":
            before(rows, [item("admit", "S")], item("commit", "R"))
        elif name == "recycled_slot":
            before(rows, [item("admit", "U")], item("commit", "T"))
        elif name == "empty_delta":
            before(rows, [item("stop", "R")], first(rows, "sync", step=2))
        elif name == "abort_vs_settle":
            before(rows, [item("stop", "U")], item("commit", "W"))
        elif name == "abort_vs_publish":
            before(rows, [item("stop", "R")], item("draft_read", "Q"))
        elif name == "child_before_parent":
            before(rows, [first(rows, "pending", path="ab")], first(rows, "pending", path="a"))
        elif name == "discard_other":
            before(rows, [item("discard", "Q")], item("recycle", "R"))
        elif name == "two_waiters":
            before(rows, [item("stop", "T")], item("stop", "W"))
        elif name == "stop_before_discard":
            before(rows, [item("stop", "Q")], item("discard", "Q"))
        elif name == "discard_before_notice":
            before(rows, [item("discard", "Q")], item("arrival", "T"))
        else:
            raise ValueError(name)

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg, original = root / "input", root / "original"
        cfg.write_text(json.dumps(dict(cases=[case])))
        with redirect_stdout(StringIO()):
            run(cfg, original)
        ar = name in ("recycled_slot", "empty_delta", "abort_vs_settle")
        return dict(change=name, **evaluate(root, cfg, original, move, ar))


if __name__ == "__main__":
    for name in ALLOWED + REJECTED:
        print(json.dumps(crossing(name), sort_keys=True))
