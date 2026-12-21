"""Reproduce E013 audit gaps with temporary copies of public records."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys, shutil, json, gzip
from experiments.E013 import audit as a
from experiments.E013.work import save


def mutate(tmp, what):
    folder = tmp / "offline"
    shutil.copytree(a.DATA / "offline", folder)
    if what in ("duplicate", "block", "extra", "swap", "reverse"):
        p = folder / "summary.gz"
        r = a.lines(p)
        if what == "duplicate":
            r[0] = r[1]
        if what == "block":
            del r[0][2]["13013"]
        if what == "extra":
            r[0][0] = "train/V/invalid"
        if what == "swap":
            r[0][1:], r[1][1:] = r[1][1:], r[0][1:]
        if what == "reverse":
            r.reverse()
        p.unlink()
        save(p, r)
    elif what in ("frequency", "unique"):
        p = folder / (what + ".gz")
        r = a.lines(p)
        p.unlink()
        save(p, r + r[:1])
    else:
        p = folder / "metrics.json"
        m = a.dec(p)
        if what == "value":
            m["selection"]["tree_guard"]["n"] += 1
        else:
            m[what] = {}
        p.write_text(json.dumps(m))
    return folder


def maximum():
    return max(a.lines(a.DATA / "model/work.jsonl.gz"), key=lambda r: r[11])


def run(root):
    def record(label, fn):
        try:
            fn()
        except Exception as exc:
            print(label, type(exc).__name__, str(exc)[:180])
        else:
            print(label, "accepted")

    for what in [
        "duplicate",
        "block",
        "unique",
        "frequency",
        "sequence",
        "selection",
        "value",
        "extra",
        "swap",
        "reverse",
    ]:
        with TemporaryDirectory() as d:
            folder = mutate(Path(d), what)
            record(what, lambda: a.independent(a.DATA / "timing", folder))
    with TemporaryDirectory() as d:
        p = Path(d)
        (p / "pooled").symlink_to(root.resolve() / "priced/pooled", target_is_directory=True)
        b = a.dec(a.DATA / "priced/ledgers.json")
        r = [r for r in a.lines(a.DATA / "priced/scenarios.jsonl.gz") if r["grid"] == "pooled"]
        r[0] = r[1]
        save(p / "scenarios.jsonl.gz", r)
        record("pooled", lambda: a.online(p, {"pooled": b["pooled"]}, {"pooled": 4902}))


def probe():
    from experiments.E013.precision import diagnose

    with TemporaryDirectory() as d:
        p = Path(d)
        r = maximum()
        print("probe", r)
        (p / "model.json").write_text(json.dumps(dict(fp64=[dict(row=r)])))
        diagnose(p)


if __name__ == "__main__":
    if sys.argv[1] == "probe":
        probe()
    else:
        run(Path(sys.argv[1]))
