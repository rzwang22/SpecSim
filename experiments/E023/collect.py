"""Prospective CPU collection. Each invocation starts one new session, with no resume of completed streams."""

import os, subprocess, time, sys
from statistics import median
from pathlib import Path
from experiments.E020.wall import setup
from experiments.E013.backend import forward_timer
from experiments.E013.work import save
from experiments.E021.live import Timers
from experiments.E021.past import prompts
from .entry import Table
from .route import measure
from .integrity import one, sha, check as require, digest
from .population import mapping
from . import reader, oracle


def add_keys(r):
    x = r["body"]
    r["sources"] = mapping(x["flow"])
    prefix = {i: prompts()[o][:] for i, o in r["sources"].items()}
    keys = []
    for j, row in enumerate(x["rounds"], 1):
        active = [i for i in row["slots"] if i]
        for stage, job in (("D1", row["d"]), ("V", row["v"])):
            if job is None:
                continue
            spec = [
                [prefix[i], path]
                for i, path in zip(active, job.get("paths", [[]] * len(active)), strict=True)
            ]
            keys.append([j, stage, digest(["pythia-e012-fp32-eager-noKV-layout13-v1", stage, spec])])
        for i, words in zip(active, row["out"], strict=True):
            prefix[i].extend(words)
    require(len(keys) == len(r["forwards"]), "windows")
    r.update(keys=keys, elapsed=r["window"][-1] - r["window"][0])


def tables(plan):
    return {a: Table(x) for a, x in plan["tables"].items()}


def attach(record, a, uid):
    record.update(uid=uid, arm=a)
    return record


def calibration(p, batches, call, clocks, records):
    context = forward_timer.set(clocks)
    try:
        for j, order in enumerate(p["cal"]):
            for k in order:
                clocks.windows = []
                start = clocks.wall()
                pred, ns = call("V", batches[k])
                finish = clocks.wall()
                (win,) = clocks.windows
                records.append([k, j, start, finish, pred, ns, win])
    finally:
        forward_timer.reset(context)


def denominator(rows):
    groups = {}
    for item in rows:
        groups.setdefault(item[0], []).append(item[5]["total"])
    require(len(groups) == 85 and all(len(t) == 5 for t in groups.values()), "calibration coverage")
    return median(map(median, groups.values()))


def run_block(s, p, folder, batch, call, clocks, invoke, prior, attempts):
    b = p["seed"]
    bank = tables(p)
    for attempt in (1, 2):
        attempts[str(b)] = attempt
        row = dict(seed=b, session=s, attempt=attempt, cal=[], runs=[], start=clocks.wall())
        try:
            calibration(p, batch, call, clocks, row["cal"])
            den = denominator(row["cal"])
            row.update(den=den, freeze=clocks.wall())
            for idx, (f, a, n) in enumerate(p["order"]):
                record = invoke(f, n, den, bank[a])
                row["runs"].append(attach(record, a, [s, b, attempt, idx]))
        except BaseException as error:
            count = len(row["cal"])
            point = (
                ["cal", count]
                if count < 425
                else ["run", len(row["runs"])]
                if "den" in row
                else ["freeze", 0]
            )
            row.update(error=type(error).__name__, stopped=clocks.wall(), point=point)
            for x in row["runs"]:
                add_keys(x)
            save(folder / f"failed-{b}-{attempt}.gz", [row])
            if type(error) is OSError and attempt == 1 and len(row["runs"]) < 184:
                a = reader.prefix(row, p, prior, s)
                bnd = oracle.prefix(row, p, prior, s)
                require(a == bnd, "attempt cursor")
                prior = a
                continue
            raise
        # No remeasurement after the final return, including serialization or storage faults.
        for x in row["runs"]:
            add_keys(x)
        save(folder / f"{b}.gz", [row])
        return [row["runs"][-1]["window"][j] for j in (5, 4, 3)]


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def session(dest, s):
    from .protocol import checked, FILE

    start = time.perf_counter_ns()
    require(s in range(1, 9) and not git("status", "--porcelain"), "clean session")
    seq = checked()
    current = seq[s - 1]
    folder = dest / f"s{s}"
    folder.mkdir(parents=True, exist_ok=False)
    clocks = Timers()
    attempts = {}
    save(
        folder / "launch.gz",
        [
            dict(
                session=s,
                pid=os.getpid(),
                start=start,
                revision=git("rev-parse", "HEAD"),
                tree=git("rev-parse", "HEAD^{tree}"),
                plan=sha(FILE),
                profile=clocks.profile(),
            )
        ],
    )
    try:
        torch, call, ids, env = setup()
        save(folder / "env.gz", [env])
        batches = {
            k: [dict(x=x, paths=p) for x, p in values]
            for k, values in one(Path("results/E019/work.gz"))["cal"].items()
        }

        grouped = {
            f: {i: ids[o] for i, o in mapping(f).items()} for f in current["blocks"][0]["tables"]["I"]
        }

        def invoke(f, n, den, t):
            return measure(f, f, n, den, grouped[f], call, t, clocks)

        with torch.inference_mode():
            start_tables = tables(current["blocks"][0])
            warm = [
                attach(invoke(f, -1, 7000000, start_tables[a]), a, [s, 0, 1, j])
                for j, (f, a) in enumerate(current["warm"])
            ]
            for job in warm:
                add_keys(job)
            save(folder / "warm.gz", warm)
            prev = warm[-1]["window"][5:2:-1]
            for p in current["blocks"]:
                prev = run_block(s, p, folder, batches, call, clocks, invoke, prev, attempts)
                print("complete", s, p["seed"], attempts[str(p["seed"])], flush=True)
    except BaseException as exc:
        save(folder / "end.gz", [dict(attempts=attempts, end=clocks.wall(), error=type(exc).__name__)])
        raise
    save(folder / "end.gz", [dict(attempts=attempts, end=clocks.wall(), error=None)])


if __name__ == "__main__":
    session(Path(sys.argv[1]), int(sys.argv[2]))
