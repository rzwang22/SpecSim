"""Separate zero-price table lookups and unmodified physical executions."""

from experiments.E019.collect import fresh
from experiments.E018.event_check import inspect
from experiments.E013.work import save
from experiments.E012.codec import pack
from experiments.E021.mapping import digest
from specsim.priced import execute
from .entry import Table, simulate, bind
from .schedule import schedule
from .format import N, ARMS, require, same, sha


def cases():
    for sess in schedule():
        for plan in sess["blocks"]:
            for a in ARMS:
                if a != "Q" and plan["seed"] != 22001:
                    continue
                t = Table(plan["tables"][a])
                for f in N:
                    yield f + "-" + a + (str(plan["seed"]) if a == "Q" else ""), f, a, t


def intervention():
    t = Table(schedule()[0]["blocks"][0]["tables"]["H"])

    def run(label, last):
        choice, _ = bind(label, t, lambda: 0)
        cfg = fresh("N01", choice, 0, "independence")
        row = cfg["requests"][2]
        row["private_target"] = row["private_target"][:-1] + pack([last])
        return execute(**cfg)

    old = run("N01", 873)
    same(old, run("N02", 873), "same policy")
    new = run("N01", 874)
    same(old["registrations"], new["registrations"], "future")
    x = next(u for u, v in zip(old["events"], new["events"]) if u != v)
    return [x["seq"], x["event"], x["step"], x["request_id"]]


def matrix(out):
    (out / "raw").mkdir()
    rows = []
    baseline = {}
    for k, f, a, t in cases():
        stamp, raw, x = simulate(f, f, k, t)
        same(x, inspect(raw, {}), "event-only " + k)
        rule = stamp["chosen"]
        projection = [
            x,
            raw["registrations"],
            [[e["physical_key"], e["duration_us"]] for e in raw["events"] if e["event"] == "start"],
        ]
        same(projection, baseline.setdefault((f, rule), projection), "role mismatch")
        path = out / "raw" / (k + ".gz")
        save(path, [raw])
        rows.append(
            [
                k,
                [
                    stamp,
                    x["ticks"],
                    len(raw["events"]),
                    len(raw["registrations"]),
                    digest(x),
                    sha(path),
                ],
            ]
        )
    save(out / "simulation.gz", rows)
    print(
        "event replay",
        len(rows),
        sum(r[2] for _, r in rows),
        sum(r[3] for _, r in rows),
        intervention(),
        flush=True,
    )
