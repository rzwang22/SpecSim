"""Additional probes outside the formal domain. No output is used to choose actions."""

from copy import deepcopy
from pathlib import Path
import sys
from .matrix import trial, digest
from .reference import verify, same, table
from .event_check import checkcase, unique
from experiments.E013.work import read


def thresholds():
    for p, r, i, field, g, grid in [
        ("4902", "IT", "S02C", "ttft", "equal", [1993, 1994, 1995]),
        ("4902", "IT", "S02B", "state", "equal", [2425, 2426, 2427]),
        ("4902", "CT", "S02B", "state", "equal", [439, 440, 500]),
        ("2000", "IT", "S01C", "ttft", "equal", [813, 814, 815]),
        ("2000", "IT", "S05A", "state", "tiered", [231, 232, 233]),
    ]:
        for t in grid:

            def run(policy):
                k = ("orig", p, t, i[:3], g, policy)
                raw, row = trial(k)
                checkcase(raw["events"][0]["case_id"], raw, row)
                same(verify(k, raw), row, "probe")
                return row["people"][i]

            x, y = run(r), run("L")
            print(p, r, t, i, g, field, x[field], y[field], x["first_late"], x["max_late"])


def expect(label, f, *args):
    try:
        f(*args)
    except ValueError as exc:
        print(label, "reject", str(exc)[:64])
    else:
        raise ValueError(("miss", label))


def mutations(out):
    # Keep a true negative flow. Change only disposable in-memory rows and refresh their hashes.
    ix = read(out / "manifest.gz")
    cases = read(out / "cases.gz")
    pairs = read(out / "pairs.gz")
    j = next(j for j, (i, x) in enumerate(cases) if i == "orig-4902-0-S03-equal-IT")
    key = ix[j][2]
    case, stats = cases[j]
    (raw,) = read(out / "raw" / (case + ".gz"))
    original = verify(key, raw)
    for fault in ["rename", "wait", "duplicate", "delete"]:
        work = deepcopy([cases[j]])
        manifest = deepcopy([ix[j]])
        if fault == "rename":
            people = work[0][1]["people"]
            people["other"] = people.pop("S03D")
        if fault == "wait":
            work[0][1]["people"]["S03D"]["wait"] += 1
        if fault == "duplicate":
            work *= 2
            manifest *= 2
        if fault == "delete":
            work.clear()
            manifest.clear()
        for m, (_, v) in zip(manifest, work, strict=True):
            m[6] = digest(v)
        print(fault, digest(manifest)[:16], digest(work)[:16])
        expect(fault + " input", table, work, [[case, original]], "cases")
        if fault == "duplicate":
            expect(fault + " events", unique, work)
        else:
            expect(fault + " events", checkcase, case, raw, dict(work).get(case))
    filtered = [x for x in pairs if x[0] != case or not x[1].endswith("-L")]
    print("negative", len(pairs), len(filtered), digest(filtered)[:16])
    expect("negative input", table, filtered, pairs, "pairs")


if __name__ == "__main__":
    thresholds()
    mutations(Path(sys.argv[1]))
