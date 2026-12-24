"""Contract integration test on the original E023 session and deterministic synthetic inputs.
No E024 timings, no inference. The synthetic test does not emit publishable observations.
"""

from collections import Counter
from fractions import Fraction as F
from experiments.E023.integrity import ROOT, exact, one, same, check, sha, HERE
from experiments.E023.audit import text, timing, expected
from experiments.E022.analysis import person
from experiments.E023.post import physical
from . import reader, oracle, post, audit, schedule, schedule_ref, individual, people


def run():
    seq = schedule.build()
    schedule_ref.validate(seq)
    x = schedule.train()
    d = {}
    for s in seq:
        tables = s["blocks"][0]["tables"]
        for i, f in enumerate(sorted(x["rows"])):
            for n in range(2):
                d[s["session"], f, n] = {
                    a: (tables[a][f], (i + 101) * (j + 1) + n * s["session"])
                    for j, a in enumerate("ILHCTQ")
                }
    g = {k: v["group"] for k, v in x["rows"].items()}
    orig = list(exact(ROOT / "schedule.gz", 8))
    streams = [h.sessions(ROOT / "cpu", orig, sha(HERE / "plan.json")) for h in (reader, oracle)]
    (z, obs), (w, ref) = [next(it) for it in streams]
    same(z, w, "block")
    bank = {
        tuple(k): (r, v) for k, r, v in zip(orig[0]["blocks"][0]["order"], z["runs"], ref, strict=True)
    }
    work = []
    for (f, a, m), (r, v), u in zip(bank, bank.values(), obs, strict=True):
        same({k: u["cost"][k] for k in v["cost"]}, v["cost"], "clock")
        same(u["keys"], v["keys"], "physical")
        skip, errors, choices = post.diagnostics(r)
        same([skip, errors, choices], [v["unvisited"], v["bad"], v["actions"]], "candidate")
        same([v["keys"], v["actions"]], list(expected(f, r["chosen"])[:2]), "keys")
        for who in r["sources"]:
            same(text(person(r["body"], who)), timing(r["body"], who), "request")
        if a in "ILH":
            work.extend(physical(1, 23001, f, a, m, r, v, bank[f, a, 1 - m]))
    result = post.score(d, g, work, {"ppm": 1})
    audit.confirm(result, d, g, work, {"ppm": 1})
    check(result["decision"]["valid"] and not result["decision"]["positive"], "negative")
    print(
        "E023 block",
        z["seed"],
        len(obs),
        "complete E024 synthetic estimand cross-check",
        "negative retained",
    )


if __name__ == "__main__":
    run()
