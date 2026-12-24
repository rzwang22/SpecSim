"""Run this source in the E023 checkout. Only temporary input copies are mutated."""

from pathlib import Path
import tempfile, shutil, sys
from copy import deepcopy
from experiments.E013.work import save
from experiments.E023 import legacy, audit, reader, oracle, post, reporting
from experiments.E023.integrity import ROOT, one, exact, Fault, check


def receipt():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        fake = tmp / "copy"
        shutil.copytree(ROOT / "cpu", fake)
        for p in fake.glob("*/launch.gz"):
            row = one(p)
            row.update(tree="0" * 40, revision="0" * 40)
            p.unlink()
            save(p, [row])
        measured = Path(sys.argv[1])

        def validate(folder):
            audit.audit(fake, folder, False)

        print(
            "old publish formal",
            post.post(fake, tmp / "official", validate, True)["status"],
            flush=True,
        )
        audit.audit(fake, measured, True)
        print("old independent formal accepted", flush=True)
        print("old post new", post.post(fake, tmp / "fresh", validate, False)["status"], flush=True)


def issues():
    z = one(ROOT / "cpu/s1/23001.gz")
    p = next(exact(ROOT / "schedule.gz"))["blocks"][0]
    r = z["runs"][0]
    check(
        [r["category"], r["arm"], r["body"]["rep"], r["body"]["idle"]] == ["8527", "I", 0, []], "origin"
    )
    for size in (1, 2):
        for side in reader, oracle:
            v = deepcopy(r)
            v["body"]["idle"] = [None] * size
            try:
                side.inspect_run(v, p["order"][0], p, v["uid"], [0, 0, 0], z["den"], False)
            except Exception as e:
                state = type(e).__name__
            else:
                state = "accepted"
            print("8527 I 0", size, side.__name__, state)
    with tempfile.TemporaryDirectory() as d:
        for n in range(4):
            path = Path(d) / str(n)
            save(path, [[j] for j in range(n)])
            try:
                audit.compare_rows(path, [[0], [1]])
            except Fault as e:
                print(n, "old fault", e.line)
            else:
                print(n, "accepted")
    data = legacy.records(legacy.OLD / "cpu")

    class Vary:
        visits = 0

        def __iter__(self):
            self.visits += 1
            for row in data:
                yield dict(row, price=1) if self.visits > 1 and row["role"] == "H" else row

    for tag, source in zip(["list", "iterator", "vary"], [data, iter(data), Vary()]):
        try:
            r = legacy.verdict(source)
            print(tag, len(data), r["status"], r["J"])
        except StopIteration:
            print(tag, "StopIteration")
    print("old pooled G", reporting.pooled(exact(ROOT / "prices.gz", 5888))["G"])


if __name__ == "__main__":
    if len(sys.argv) == 2:
        receipt()
    else:
        issues()
