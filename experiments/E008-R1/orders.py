"""Reorder only the chosen independent records. Use the untouched tables as controls."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import sys

from mutations import before, evaluate, first, roots, run, source

GOOD = (
    "ar_commits",
    "ar_reads",
    "enqueue_wave",
    "sd_reads",
    "sd_interleaved",
    "sd_settle",
    "sd_publish",
    "siblings",
    "mixed",
    "zero_wave",
    "gap_member",
)
BAD = (
    "fifo",
    "read_after_verdict",
    "stop_before_commit",
    "reuse_live_slot",
    "early_step",
    "switch_member",
    "after_stop",
    "escape_before_return",
    "duplicate_queued",
)


def sample(name):
    c = source("both")
    if name == "gap_member":
        return source("targetgap")
    if name in ("mixed", "zero_wave", "reuse_live_slot"):
        a, b = c["requests"]
        b.update(limit=3, private_target="cde", drafts={"": ["c"], "cd": []})
        c["requests"] += [roots("Z", 0, ""), roots("U", 4, "␃"), roots("T", 10, "t")]
    if name == "siblings":
        r = c["requests"][0]
        r["drafts"][""].append("x")
        r["scores"][""].append(["x", 50])
    return c


def move(rows, name):
    def one(kind, r=None, step=1):
        return first(rows, kind, step=step, **({"request_id": r} if r else {}))

    def block(r, *events):
        return [e for e in rows if e["step"] == 1 and e["event"] in events and e["request_id"] == r]

    if name == "ar_commits":
        before(rows, [one("commit", "B")], one("commit", "A"))
    elif name in ("ar_reads", "sd_reads", "gap_member"):
        a, b = ("R", "Q") if name == "gap_member" else ("A", "B")
        before(rows, block(b, "target_read", "verdict"), one("target_read", a))
    elif name in ("enqueue_wave", "zero_wave", "fifo"):
        arrivals = [one("arrival", "B", 0)]
        if name == "zero_wave":
            arrivals += [one("arrival", "Z", 0), one("stop", "Z", 0)]
        before(rows, arrivals, one("enqueue", "A", 0))
        if name == "fifo":
            before(rows, [one("enqueue", "B", 0)], one("enqueue", "A", 0))
    elif name == "sd_publish":
        before(rows, block("B", "draft_read", "pending"), one("draft_read", "A"))
    elif name == "sd_interleaved":
        before(rows, [one("target_read", "B")], one("verdict", "A"))
    elif name in ("sd_settle", "mixed"):
        before(rows, block("B", "accept", "commit", "retire"), one("accept", "A"))
        if name == "mixed":
            before(rows, block("B", "target_read", "verdict"), one("target_read", "A"))
    elif name == "siblings":
        a, b = block("A", "retire")
        before(rows, [b], a)
    elif name == "read_after_verdict":
        before(rows, [one("verdict", "B")], block("B", "target_read")[-1])
    elif name == "stop_before_commit":
        before(rows, [one("stop", "A")], one("commit", "A"))
    elif name == "reuse_live_slot":
        before(rows, [one("admit", "U")], one("recycle", "A"))
    elif name == "early_step":
        before(rows, [one("step", step=2)], one("commit", "B"))
    elif name == "switch_member":
        first(rows, "start", stage="V")["members"].reverse()
    elif name == "after_stop":
        before(rows, [one("stop", "B"), one("recycle", "B")], one("commit", "B"))
    elif name == "escape_before_return":
        before(rows, [first(rows, "create", stage="Y")], one("verdict", "B"))
    elif name == "duplicate_queued":
        e = one("enqueue", "A", 0)
        rows.insert(rows.index(e), dict(e))
    else:
        raise ValueError(name)


def probe_order(name, save=False):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        cfg, out = folder / "config", folder / "original"
        cfg.write_text(json.dumps(dict(cases=[sample(name)])))
        with redirect_stdout(StringIO()):
            run(cfg, out)
        ar = name.startswith("ar_") or name == "early_step"
        result = evaluate(folder, cfg, out, lambda rows: move(rows, name), ar)
        if save:
            for line in (folder / "trial" / "events.jsonl").read_text().splitlines():
                if json.loads(line)["case_id"] == result["case"]:
                    print(line)
        return dict(change=name, **result)


if __name__ == "__main__":
    if "--sample" in sys.argv:
        probe_order("ar_commits", True)
    else:
        for name in GOOD + BAD:
            print(json.dumps(probe_order(name), sort_keys=True))
