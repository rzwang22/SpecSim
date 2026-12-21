"""Run via stdin from an unmodified E016 checkout, with E017 output as input."""

import sys
from pathlib import Path
from experiments.E013.work import read
from experiments.E016.matrix import args, grant
from specsim.staged import execute


def projection(log):
    return [
        {k: v for k, v in x.items() if k not in ("case_id", "seq")}
        for x in log
        if x["stage"] or x["event"] in ("admit", "stop", "sync", "recycle", "commit")
    ]


def run(out):
    matched = forced = tokens = 0
    for case, g, (a, p, t, f, h, r), *_ in read(out / "manifest.gz"):
        if a != "orig" or g == "reverse":
            continue
        natural = r in ("A", "L")
        if not natural and not (
            not t
            and h == "equal"
            and (p == "4902" or p == "shape" and f in ("S02", "S03", "S07", "S08"))
        ):
            continue
        (raw,) = read(out / "raw" / (case + ".gz"))
        log = raw["events"]
        kw = args((p, f, h, r if natural else "L"))
        plans = (
            None
            if natural
            else [
                grant(kw["case"], x["step"], "begin", x["frozen"], "A" if x["action"] == "A" else "D")
                for x in log
                if x["event"] == "begin"
            ]
        )
        ref = execute(**kw, plan=plans)
        if ref["registrations"] != raw["registrations"] or projection(ref["events"]) != projection(log):
            raise ValueError(case)
        matched += natural
        forced += not natural
        tokens += sum(len(e["tokens"]) for e in log if e["event"] == "commit")
    print("E016 A/L", matched, "representative", forced, "tokens", tokens)
    if (matched, forced, tokens) != (472, 60, 532 * 48):
        raise ValueError("scope")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
