"""Black-box mutations. All writes go to disposable copies."""

from pathlib import Path
import shutil, sys, json
from tempfile import TemporaryDirectory
from experiments.E013.work import save, read
from experiments.E016 import reference, event_check
from experiments.E016.matrix import trial, flips, digest, stats
from experiments.E016.release import inventory
from experiments.E016.fit import fit
from specsim.staged import Layers, execute
from specsim.staged_replay import replay

KEY = ("2000", "S01", "equal", "U")


def short(delay=1):
    return dict(
        requests=[
            dict(
                id=i,
                arrival_us=t,
                prompt_tokens=7,
                limit=1,
                method="tree",
                budget=3,
                capacity=4,
                depth=2,
                private_target="a",
            )
            for i, t in zip("PQ", [0, delay])
        ],
        curve=fit()[0],
        fees=dict(a=100, b=200),
        source=Layers({(i, ""): [] for i in "PQ"}, {}),
    )


def changed(step):
    raw, row = trial(KEY)
    if step:
        return next((x, z) for x, z in flips(KEY, raw) if x["plan"][0]["step"] == step)
    for e in raw["events"]:
        e["case_id"] = "flip/" + "-".join(KEY) + "-0"
    return raw, row


def rewrite(p, data):
    p.unlink()
    save(p, data)


def substitute(out, step):
    p = out / "manifest.gz"
    table = out / "tables/cases.gz"
    index = read(p)
    raw, row = changed(step)
    case = raw["events"][0]["case_id"]
    for x in index:
        if x[2] == "flip" and x[1] == list(KEY):
            old = x[0]
            (out / "raw" / x[3]).unlink()
            x[0] = case
            x[3] = case.replace("/", "_") + ".gz"
            x[4:] = [
                len(raw["events"]),
                len(raw["registrations"]),
                digest(raw),
                digest(raw["registrations"]),
                digest(row),
            ]
            save(out / "raw" / x[3], [raw])
            break
    rewrite(p, index)
    rewrite(table, [[case, row] if i == old else [i, v] for i, v in read(table)])


def mutate(out, name):
    if name in ("0", "14"):
        return substitute(out, int(name))
    for stem in name.split("+"):
        if stem in ("fit", "diagnostic"):
            (out / f"tables/{stem}.json").write_text("{}")
        else:
            p = out / f"tables/{stem}.gz"
            rows = read(p)
            if stem == "cases":
                rows.append(rows[0])
            else:
                rows[0][-1] += 123456
            rewrite(p, rows)


def show(f, *args):
    try:
        f(*args)
    except ValueError as e:
        return "reject " + str(e)[:72]
    return "accept"


def sample():
    for n in [0, 1]:
        e = execute(**short(n))["events"]
        print("arrival", n, e[-1]["t_us"], show(replay, e))
    for x in e:
        if x["request_id"] == "Q" and x["event"] in ("arrival", "enqueue"):
            x["t_us"] = 0
    print("late callback", show(replay, e))
    k = ("4902", "S01", "equal", "F")
    raw, r = trial(k)
    e = raw["events"]
    a, b = [
        i
        for i, x in enumerate(e)
        if x["step"] == 4
        and x["request_id"] == "S01A"
        and x["event"] == "retire"
        and x["producer"].endswith("D1")
    ]
    e[a], e[b] = e[b], e[a]
    e[a]["seq"], e[b]["seq"] = a + 1, b + 1
    print("siblings", a + 1, b + 1, e[a]["t_us"], show(replay, e), show(reference.verify, k, raw))
    try:
        e = execute(**(short(0) | dict(fees=dict(a=100, b=200, total=1))))["events"]
        print("bad total", e[-1]["t_us"], show(replay, e))
    except ValueError:
        print("bad total rejected before dispatch")
    print(
        "S01C",
        *[
            r["people"]["S01C"]["response"]
            for x, r in [trial((*KEY[:-1], "L")), trial(KEY), changed(11), changed(14)]
        ],
    )


if __name__ == "__main__":
    sample()
    base = Path(sys.argv[1])
    for variant in (
        "0",
        "14",
        "pairs",
        "scan",
        "fit",
        "diagnostic",
        "pairs+scan+fit+diagnostic",
        "cases",
    ):
        with TemporaryDirectory() as t:
            out = Path(t) / "copy"
            shutil.copytree(base, out, ignore=shutil.ignore_patterns("stress"))
            mutate(out, variant)
            print(variant, "publication", inventory(out) == inventory(base), flush=True)
            for label, checker in (("events", event_check.audit), ("input", reference.audit)):
                print(variant, label, show(checker, out), flush=True)
