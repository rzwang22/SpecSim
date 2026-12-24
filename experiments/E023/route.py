"""Real entry overhead for measurement. Simulation has zero-time binding before Engine.run."""

from pathlib import Path
from experiments.E020.wall import flow
from experiments.E013.backend import forward_timer
from experiments.E013.work import save
from .entry import bind, Table, direct
from .integrity import same, check, digest
from .population import run, config, execute
from .plan import forecast, population


def simulate(f, label, key, table, pick=direct):
    a, r = bind(label, table, lambda: 0, pick)
    return r, *run(f, a, key)


def measure(f, label, rep, den, ids, call, table, clocks, pick=direct):
    first = True

    def now():
        nonlocal first
        if first:
            first = False
            return window[0]
        return clocks.wall()

    clocks.windows = []
    context = forward_timer.set(clocks)
    try:
        window = clocks.open()
        choice, receipt = bind(label, table, clocks.wall, pick)
        body = flow(f, choice, rep, den, ids, call, now)
        outer = clocks.close(window)
    finally:
        forward_timer.reset(context)
    return dict(receipt, body=body, window=outer, forwards=clocks.windows)


def intervention():
    def trial(changed):
        x = config("8561", "L", "sealed")
        r = x["requests"][-1]
        if changed:
            r["private_target"] = r["private_target"][:-1] + chr(983040 + 777)
        return execute(**x)

    old, new = trial(False), trial(True)
    a = next(x for x, y in zip(old["events"], new["events"]) if x != y)
    check(a["event"] == "target_read" and a["request_id"] == "8561D", "private")
    return a["event"], a["request_id"], a["seq"]


def matrix(folder):
    (folder / "roles").mkdir(parents=True)
    index = []
    ne = nr = 0
    for a, values in forecast()["tables"].items():
        t = Table(values)
        for f in values:
            name = f + "-" + a
            stamp, raw, x = simulate(f, f, name, t)
            namepath = digest(x.pop("rounds"))
            gold = population()[f][values[f] == "L"]
            same(dict(x, path=namepath), {k: u for k, u in gold.items() if k != "raw"}, name)
            save(folder / "roles" / (name + ".gz"), [raw])
            index.append([name, [stamp, x["projection"], digest(raw)]])
            ne += x["events"]
            nr += x["jobs"]
    save(folder / "roles.gz", index)
    print("engine and event replay", len(index), ne, nr, "private suffix", intervention())


if __name__ == "__main__":
    import sys

    matrix(Path(sys.argv[1]))
