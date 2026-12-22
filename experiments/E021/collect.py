"""One clean process per session. No result-dependent resampling."""

import os, subprocess, sys, time
from pathlib import Path
from statistics import median
from experiments.E013.backend import forward_timer
from experiments.E013.work import read, save, sha
from experiments.E020.wall import setup
from .live import Timers, execute
from .past import jobs
from .route import Router
from .protocol import checked, FILE


def git(*argv):
    return subprocess.check_output(["git", *argv], text=True).strip()


def add_keys(r):
    r["keys"] = [list(j[:3]) for j in jobs(r["body"])]
    r["elapsed"] = r["window"][-1] - r["window"][0]
    if len(r["keys"]) != len(r["forwards"]):
        raise ValueError("forward coverage")


def run_block(block, folder, batch, call, timers, measure):
    b = block["seed"]
    for attempt in (1, 2):
        row = dict(seed=b, attempt=attempt, cal=[], runs=[])
        try:
            token = forward_timer.set(timers)
            try:
                for j, names in enumerate(block["cal"]):
                    for k in names:
                        timers.windows = []
                        start = timers.wall()
                        ans, ns = call("V", batch[k])
                        end = timers.wall()
                        (win,) = timers.windows
                        row["cal"].append([k, j, start, end, ans, ns, win])
            finally:
                forward_timer.reset(token)
            den = median(median(u[5]["total"] for u in row["cal"] if u[0] == k) for k in batch)
            row.update(den=den, freeze=timers.wall())
            for f, a, n in block["order"]:
                row["runs"].append(measure(f, a, n, den))
        except BaseException as exc:
            row.update(error=type(exc).__name__, stopped=timers.wall())
            save(folder / f"failed-{b}-{attempt}.gz", [row])
            if type(exc) is OSError and attempt == 1:
                continue
            raise
        # A complete block is never repeated, even on subsequent I/O or analysis failures.
        for r in row["runs"]:
            add_keys(r)
        save(folder / f"{b}.gz", [row])
        return attempt


def run(dest, s):
    start = time.perf_counter_ns()
    if s not in [1, 2] or git("status", "--porcelain"):
        raise ValueError("session requires clean checkout")
    plan = checked()
    session = plan["sessions"][s - 1]
    router = Router(plan["mapping"]["two"])
    folder = dest / f"s{s}"
    folder.mkdir(parents=True)
    timers = Timers()
    meta = dict(
        session=s,
        pid=os.getpid(),
        start=start,
        revision=git("rev-parse", "HEAD"),
        tree=git("rev-parse", "HEAD^{tree}"),
        plan=sha(FILE),
        profile=timers.profile(),
    )
    save(folder / "launch.gz", [meta])
    attempts = {}
    try:
        torch, call, ids, env = setup()
        save(folder / "env.gz", [env])
        batch = {
            k: [dict(x=x, paths=p) for x, p in rows]
            for k, rows in read(Path("results/E019/work.gz"))[0]["cal"].items()
        }

        def measure(f, a, n, den):
            return execute(f, a, n, f, den, ids, call, router, timers)

        with torch.inference_mode():
            warm = [measure(f, a, -1, plan["warm_den"]) for f, a in session["warm"]]
            for r in warm:
                add_keys(r)
            save(folder / "warm.gz", warm)
            for p in session["blocks"]:
                n = run_block(p, folder, batch, call, timers, measure)
                attempts[str(p["seed"])] = n
                print("complete", p["seed"], n, flush=True)
    except BaseException as exc:
        save(folder / "end.gz", [dict(attempts=attempts, end=timers.wall(), error=type(exc).__name__)])
        raise
    save(folder / "end.gz", [dict(attempts=attempts, end=timers.wall(), error=None)])


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]))
