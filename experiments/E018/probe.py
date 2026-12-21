"""A0 minimal inputs and in-memory historical mutations."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from experiments.E013.work import read, save
from experiments.E017 import micro, ledger, report_check
from experiments.E017.hand import setup
from specsim import staged, switching, staged_replay, switch_replay

DATA = Path("results/E017")


def altered(tag):
    rows = read(DATA / "cpu.gz")
    e, c, a, d, *_ = rows
    if tag == "answer":
        a["S01/L/1/V"][0][0] = 0
    if tag == "calls":
        rows[4][4]["calls"] = 0
    if tag == "index":
        rows[5][1] = 1
    if tag == "root":
        c["S01/L/1"]["members"][0]["prefix"] = [1]
    if tag == "shape":
        c["S01/L/1"]["shape"]["V"][0] = 1
    if tag == "drop":
        rows.pop()
    if tag == "range":
        rows[6][1] = 5
    if tag == "ref":
        e["refs"]["train/V/bad"] = e["refs"].pop(next(iter(e["refs"])))
    if tag == "key":
        a["S01/L/01/V"] = a.pop("S01/L/1/V")
    if tag == "score":
        a["S01/L/1/D1"][0][0][1] += 1
    if tag == "order":
        rows[4:] = reversed(rows[4:])
    return rows


def reports(tag):
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        p = folder / "cpu.gz"
        save(p, altered(tag))
        for name in ["cases.gz", "manifest.gz"]:
            (folder / name).symlink_to((DATA / name).resolve())
        orig = report_check.DATA
        report_check.DATA = folder
        try:
            for label, f in [
                ("micro", lambda: micro.report(p)),
                ("ledger", lambda: ledger.cpu(folder)),
                ("report", report_check.run),
            ]:
                try:
                    with redirect_stdout(StringIO()):
                        f()
                except ValueError as exc:
                    yield label, str(exc)[:105]
                else:
                    yield label, "accepted"
        finally:
            report_check.DATA = orig


def probe():
    for runner, consumer in [(staged, staged_replay), (switching, switch_replay)]:
        for tag in ["default", "goal", "phase_cap", "method", "service", "duplicate", "masked", "gap"]:
            kw = setup("L", 0, False, 0 if tag in ("duplicate", "masked", "gap") else None)
            if runner == staged:
                kw.pop("tau")
            if tag in ("goal", "phase_cap", "method", "service"):
                kw["requests"][0][tag] = {
                    "method": "block",
                    "service": dict(first_budget_us=8, period_us=1),
                }.get(tag, 1)
            if tag in ("duplicate", "masked"):
                kw["source"].first["p", ""] = [("a", 400), ("a", 200)]
            if tag in ("gap", "masked"):
                del kw["source"].first["q", ""]
            print(runner.__name__, tag, end=" ")
            try:
                log = runner.execute(**kw)["events"]
                print(log[-1]["t_us"], log[-1]["covered"], end=" ")
                consumer.replay(log)
                print("accepted")
            except ValueError as exc:
                print("reject", str(exc)[:115])
    for tag in ("clean", "answer", "calls", "index", "order"):
        print(tag, list(reports(tag)))


if __name__ == "__main__":
    probe()
