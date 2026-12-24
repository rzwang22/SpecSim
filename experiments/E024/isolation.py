"""Tripwire checks for accidental use of the new CPU tree."""

from unittest.mock import patch
from pathlib import Path
from experiments.E023.integrity import check, same, one, exact, wire, sha
from . import schedule, schedule_ref


def exercise(side, mode, tmp_path):
    # Force cold training once per side during a full probe. The fake test branch is never an argument.
    d = tmp_path / "cpu"
    d.mkdir()
    if mode != "hidden":
        (d / "new").write_bytes(wire([6, 5, 4, 3, 2, 1] if mode == "shuffle" else [10**16]))
    else:
        d.chmod(0)
    old_open = Path.open

    def guard(p, *args, **kwargs):
        if d in p.parents or Path("results/E024/cpu") in p.parents:
            raise AssertionError("test timing read")
        return old_open(p, *args, **kwargs)

    try:
        with patch.object(Path, "open", guard):
            module = schedule_ref if side else schedule
            if mode == "hidden":
                module.train.cache_clear()
                if side:
                    schedule_ref.build.cache_clear()
            x = module.train()
            seq = module.build()
            check(wire(x) + b"\n" == Path("results/E024/training.json").read_bytes(), "fit")
            same(seq, list(exact(Path("results/E024/schedule.gz"), 6)), "future isolation")
            from .matrix import trial

            first = next(exact(Path("results/E024/index.gz"), 3312, list))
            s, f, a = first[:3]
            job = trial(s, f, a, seq[0]["blocks"][0]["tables"][a])
            from experiments.E023.integrity import digest

            same(
                [digest(job["raw"]["events"]), digest(job["raw"]["registrations"]), job["lookup"]],
                first[4:7],
                "trajectory",
            )
        return True
    finally:
        d.chmod(0o700)
