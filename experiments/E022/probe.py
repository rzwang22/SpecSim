"""Local mutations of the audited E021 release only; all copies are disposable."""

import json, tempfile, shutil
from pathlib import Path
from unittest.mock import patch
from experiments.E013.work import read, save
from experiments.E021 import live, route, post

OLD = Path("results/E021/cpu")


def copy(tmp, case):
    folder = tmp / "cpu"
    shutil.copytree(OLD, folder)

    def update(p, fn):
        (x,) = read(p)
        fn(x)
        p.unlink()
        save(p, [x])

    a = folder / "s1"
    if case in ("early", "made_up"):
        update(a / "21001.gz", lambda z: z.update(attempt=2))
        update(a / "end.gz", lambda z: z["attempts"].update({"21001": 2}))
        left = read(a / "warm.gz")[-1]["window"][-1]
        right = read(a / "21001.gz")[0]["cal"][0][2]
        save(
            a / "failed-21001-1.gz",
            [
                dict(
                    seed=21001,
                    attempt=1,
                    error="OSError",
                    cal=[],
                    runs=[] if case == "early" else [{"made_up": 1}],
                    stopped=(left + right) // 2,
                )
            ],
        )
    if case == "idle":
        update(a / "21001.gz", lambda z: z["runs"][0]["body"].update(idle=""))
    if case == "clock":
        update(a / "launch.gz", lambda m: m["profile"]["clocks"]["thread_time"].update(resolution=True))
    if case == "machine":
        for s in ("s1", "s2"):
            update(folder / s / "env.gz", lambda v: v.update(machine=None))
    return folder


def selector(count):
    def choose(category, lookup):
        for _ in range(count):
            lookup(category)
        return "IT"

    return choose


def dummy(stage, batch):
    if stage == "D1":
        return [[(1, 240000), (2, 230000)] for _ in batch], {}
    return [[0] * (1 + len(r["paths"])) for r in batch], {}


def legacy(kind, count):
    lookup = route.Router(route.freeze()["two"])
    spy = []

    def override(a, f, t):
        def measured(k):
            spy.append(k)
            return t(k)

        return selector(count)(f, measured)

    if kind == "cpu":
        tick = iter(range(10, 10000)).__next__
        with patch.object(live, "enter", override):
            result = live.execute(
                "N01",
                "H",
                0,
                "N01",
                1,
                {"N01" + s: [1] for s in "ABCD"},
                dummy,
                lookup,
                live.Timers(tick, tick, tick),
            )
    else:
        with patch.object(route, "enter", override):
            result = route.simulate("N01", "H", "N01", lookup)[0]
    return len(spy), result["lookups"]


if __name__ == "__main__":
    for kind in ("sim", "cpu"):
        print(kind, "actual/reported", [legacy(kind, n) for n in range(3)], flush=True)
    for tag in ("early", "made_up", "idle", "clock", "machine"):
        with tempfile.TemporaryDirectory() as t:
            root = copy(Path(t), tag)
            print(
                tag,
                "untrusted",
                post.assess(root, "E021")["status"],
                "formal",
                post.assess(root, "E021", True)["status"],
                flush=True,
            )
    from experiments.E021.oracle import block

    z = read(OLD / "s1/21001.gz")[0]
    z["runs"][0]["body"]["idle"] = ""
    print("legacy oracle idle accepted", len(block(z, 21001)[1]))
