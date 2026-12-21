"""Small sealed E012 transformations. Execute at the red or green Git object."""

from pathlib import Path
import csv, gzip, inspect, json, math, sys, tempfile, traceback

sys.path.insert(0, "tests")
from test_e013_a0 import make, eos_run, cover, integer, adapter, verify, TRACE


def main(tmp):
    for mode in ("reverse", "tiny", "boundary"):
        d = tmp / mode
        p = make(d, mode)
        print(mode, "coverage", cover(d, p))
        for label, fn in [
            ("integer", integer.reference),
            ("adapter", lambda p: list(adapter.requests(p))),
        ]:
            try:
                print(label, "accepted, original semantics", fn(p) == fn(TRACE))
            except ValueError as e:
                print(label, "rejected", str(e))
        edge = adapter.read(p, "trees")[0]["queries"][0]
        a, b = [e["p"] for e in edge["edges"]]
        if mode == "boundary":
            print("max total mass", a + b + 50275 * b * math.exp(-100))
    p, out = eos_run(tmp)
    with (out / "runs.csv").open() as src, gzip.open(tmp / "runs.csv.gz", "wt") as dest:
        rr = csv.DictReader(src)
        w = csv.DictWriter(dest, fieldnames=[*rr.fieldnames, "ok"])
        w.writeheader()
        with (out / "slo_requests.csv").open() as sr:
            people = list(csv.DictReader(sr))
        for row in rr:
            w.writerow(
                dict(
                    row,
                    ok=json.dumps(
                        sorted(
                            r["request_id"]
                            for r in people
                            if r["case_id"] == row["case_id"] and r["prefix_ok"] == "True"
                        )
                    ),
                )
            )
    try:
        if "truth" in inspect.signature(verify.people).parameters:
            verify.people(tmp / "matrix", tmp, truth=integer.reference(p)[0], full=False)
        else:
            verify.people(tmp / "matrix", tmp)
    except AssertionError as exc:
        print("EOS rejected at", traceback.extract_tb(exc.__traceback__)[-1].line)
    else:
        print("EOS delivered once and checked")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        main(Path(d))
