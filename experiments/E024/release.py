"""Reproduction and clean new data post. No automatic measurement."""

from pathlib import Path
import sys, subprocess
from experiments.E023.integrity import check, same, wire, decode, one, exact, sha
from .check import inspect, manifest
from .protocol import ROOT
from . import matrix, post, schedule, schedule_ref
from .strict import historical


def finish(cpu, out, formal):
    r = post.post(cpu, out, formal)
    print("post", r.get("source"), r["status"], r.get("primary"), r.get("error"), flush=True)
    check(r["status"] in ("complete", "incomparable"), "failed publication")


def full(out):
    inspect()
    out.mkdir(parents=True)
    sim = out / "sim"
    matrix.generate(sim)
    subprocess.run([sys.executable, "-S", "-m", "experiments.E024.schedule_ref", sim], check=True)
    for k in ("training.json", "forecast.json", "order.tsv", "schedule.gz", "index.gz"):
        check((ROOT / k).read_bytes() == (sim / k).read_bytes(), k)
    for p in (ROOT / "events").glob("*.gz"):
        check(sha(p) == sha(sim / "raw" / p.name), p.name)
    finish(ROOT / "cpu", out / "measured", True)
    from .views import render

    render(out / "measured")
    inventory = manifest(out)
    record = ROOT / "business.json"
    if record.exists():
        same(decode(record.read_bytes()), inventory, "business")
    print("regenerated", inventory["files"], inventory["collection"])


def quick():
    from .analysis import pool
    from .stats_ref import pool as independent
    from experiments.E023.integrity import ROOT as prev

    historical(prev / "cpu")
    inspect()
    seq = schedule.build()
    schedule_ref.validate(seq)
    same(seq, list(exact(ROOT / "schedule.gz", 6)), "order")
    same(schedule.report(seq), decode((ROOT / "forecast.json").read_bytes()), "forecast")
    same(schedule.train(), decode((ROOT / "training.json").read_bytes()), "fit")
    for path in (ROOT / "events").glob("*.gz"):
        s, f, a = path.stem.split("-")
        r = matrix.trial(int(s), f, a, seq[int(s) - 1]["blocks"][0]["tables"][a])
        same(r, one(path), f)
        schedule_ref.inspect(r, int(s), f, a)
    expected = [x for x in schedule.report(seq)["totals"]]
    panel = [[row[a][-1] for a in schedule.ARMS] for row in expected]
    check(pool(panel)["G"] == independent(panel)["G"] == -10984, "P")
    if (ROOT / "summary.json").exists():
        from .audit import confirm
        from experiments.E023.audit import text

        x = decode((ROOT / "summary.json").read_bytes())
        cells = {}
        for s, b, attempt, j, f, a, n, rule, den, h, t, cost in exact(ROOT / "prices.gz", 6624, list):
            plan = seq[s - 1]["blocks"][(b - 24001) % 4]
            same([f, a, n], plan["order"][j], "price label")
            cells.setdefault((s, f, n), {})[a] = [rule, t]
        from .stats_ref import study

        v = text(study(cells, {k: q["group"] for k, q in schedule.train()["rows"].items()}))
        same(v, {k: x["performance"][k] for k in v}, "recomputed")
        print("CPU", x["status"], x["primary"], x["performance"]["decision"])
    print(
        "theta",
        schedule.train()["theta"],
        "balanced positions",
        schedule.report(seq)["cells"],
        "P",
        -10984,
    )


if __name__ == "__main__":
    if sys.argv[1] == "case":
        quick()
    elif sys.argv[1] == "post":
        finish(Path(sys.argv[2]), Path(sys.argv[3]), False)
    else:
        full(Path(sys.argv[1]))
