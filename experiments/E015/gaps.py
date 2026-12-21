"""Minimal pre-fix probes for the audited baseline."""

from experiments.E014.matrix import trial, T, AR, summary
from experiments.E014.bounds import verify_full as verify
from experiments.E013.work import read, DATA
from specsim.context_replay import reconstruct
from specsim.service import observe


def sample(policy=AR, target=1, limit=12, first=14000, period=6000, count=1, missing=False, eos=False):
    def cut(a):
        a["requests"] = a["requests"][:count]
        a["deadlines"] = {q["id"]: dict(first_budget_us=first, period_us=period) for q in a["requests"]}
        if not count:
            return
        x = a["requests"][0]
        x.update(limit=limit, private_target="␃" if eos else x["private_target"][:target])
        if limit == 0:
            x["arrival_us"] = 64
        if missing:
            for k in ("scores", "drafts"):
                x[k].pop("", None)

    return trial(4902, "equal", "Y", "S01", policy, transform=cut)


def probe():
    for p in (AR, T):
        l, j = sample(p)
        r = reconstruct(l)["summary"]
        print(
            p,
            l[-1]["covered"],
            observe(l)["slo_requests"][0]["state"],
            r["ok"],
            r["latency"],
            r["ttft"],
        )

    def call(name, fn):
        try:
            fn()
        except Exception as e:
            print(name, type(e).__name__, str(e)[:85])
        else:
            print(name, "accepted")

    for n in (0, 1, 2):
        l, j = sample(limit=0, count=n)
        call("zero-projection-" + str(n), lambda: summary(l, j))
        call("zero-replay-" + str(n), lambda: reconstruct(l))
    for p, x in [
        ("tree_rate", {999: []}),
        ("tree_rate", {"1": []}),
        ("tree_rate", {1: None}),
        (AR, {1: []}),
        ("tree_rate", {1: []}),
    ]:
        call(p + repr(x), lambda: trial(4902, "equal", "Y", "S01", p, force=x))
    for name in ("S01", "examples"):
        for j, r in enumerate(read(DATA.parent / f"E014/tables/{name}.gz")):
            call(name + str(j), lambda: reconstruct(r["events"]))
    data = read(DATA.parent / "E014/bounds.gz")
    for s, k in [
        ("empty", []),
        ("subset", data[:1]),
        ("no_receipts", [{x: y for x, y in data[0].items() if x != "receipts"}]),
    ]:
        call(s, lambda: verify(k))


if __name__ == "__main__":
    probe()
