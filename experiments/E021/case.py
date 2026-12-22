"""Additional counterexamples and a production-side replay of observed E021 calls.

Only for the frozen, continuous CPU traces. No network, timings or optimizer from
the independent audit are used. Replay is not a fresh hardware measurement.
"""

from experiments.E013.work import read
from experiments.E012.codec import canonical, pack
from experiments.E019.collect import fresh
from experiments.E020.wall import flow
from specsim.priced import execute
from .route import enter, Router
from .mapping import ROOT, freeze, digest
from .past import prompts


def intervene():
    h = Router(freeze()["two"])

    def play(category, suffix):
        # The public call precedes creation of the private request objects.
        bound = enter("H", category, h)
        config = fresh("N01", bound, 0, "N01-probe")
        target = config["requests"][2]
        prefix = target["private_target"][:-1]
        target["private_target"] = prefix + pack([suffix])
        return bound, execute(**config)

    arm, old = play("N01", 873)
    assert (arm, old) == play("N02", 873)
    arm2, new = play("N01", 874)
    assert arm == arm2 == "IT" and old["registrations"] == new["registrations"]
    x = next(a for a, b in zip(old["events"], new["events"]) if a != b)
    assert (x["event"], x["step"], x["request_id"]) == ("target_read", 17, "N01C")
    assert play("N03", 873)[0] == "L"
    print("private suffix", x["seq"], x["event"], x["step"], x["request_id"])


def rerun(rec, h):
    # Drive the same E020 execution path with the measured clock observations
    # and measured model responses, checking the physical input before each read.
    x = rec["body"]
    if x["idle"]:
        raise ValueError("requires busy trace")
    stamps = [rec["window"][0]]
    jobs = []
    for j, o in enumerate(x["rounds"], 1):
        stamps.extend([o["boundary"], o["scheduled"]])
        d = o["d"]
        if d:
            stamps.extend([d[k] for k in ("start", "done", "split", "selected")])
            jobs.append((j, d["edges"], d["ns"]))
        v = o["v"]
        stamps.extend([v["start"], v["done"], o["commit"], o["end"]])
        jobs.append((j, v["pred"], v["ns"]))
    answers = iter(zip(jobs, rec["keys"], strict=True))

    def call(stage, args):
        rows = [[r, []] for r in args] if stage == "D1" else [[r["x"], r["paths"]] for r in args]
        (j, pred, ns), key = next(answers)
        if key != [j, stage, digest(["pythia-e012-fp32-eager-noKV-layout13-v1", stage, rows])]:
            raise ValueError("input before call")
        return pred, ns

    ticks = iter(stamps)
    rule = enter(rec["arm"], rec["category"], h)
    replay = flow(x["flow"], rule, x["rep"], x["den"], prompts(), call, ticks.__next__)
    if (
        next(answers, None) is not None
        or next(ticks, None) is not None
        or canonical(replay) != canonical(x)
    ):
        raise ValueError("flow replay")
    return len(jobs)


def main():
    intervene()
    h = Router(freeze()["two"])
    times = []
    for path in sorted((ROOT / "cpu").glob("s*/21*.gz")):
        (block,) = read(path)
        times.extend(rerun(r, h) for r in block["runs"])
    print("measured-response replay", len(times), sum(times))
    r = read(ROOT / "cpu/s1/21001.gz")[0]["runs"][0]
    r["keys"][0][-1] = "x"
    try:
        rerun(r, h)
    except ValueError as e:
        if str(e) != "input before call":
            raise
        print("forged first key rejected")
    else:
        raise ValueError("forged input accepted")


if __name__ == "__main__":
    main()
