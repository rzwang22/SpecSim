"""Small deterministic engine cases and restricted fixed-path identities."""

from experiments.E016.fit import fit, scalar
from specsim.staged import Layers
from specsim.switching import execute, control


def saving(a, tau, previous, following):
    return a + tau * sum((mode == "A") - (mode == "L") for mode in (previous, following))


def interaction(v, trigger):
    return v[trigger + "T"] - v[trigger] - v["T"] + v["L"]


def setup(rule, tau, hit, when):
    p = dict(
        id="p",
        prompt_tokens=7,
        private_target="abc",
        limit=3,
        arrival_us=0,
        method="tree",
        budget=3,
        depth=2,
        capacity=4,
    )
    batch = [p]
    queries = {("p", ""): [], ("p", "a"): [("b", 900)] if hit else [], ("p", "ab"): []}
    if when is not None:
        batch.append(dict(p, id="q", private_target="d", limit=1, arrival_us=when))
        queries["q", ""] = []
    return dict(
        requests=batch,
        source=Layers(queries, None),
        fees=scalar(4902),
        curve=fit()[0],
        rule=rule,
        tau=tau,
        case=f"hand/{rule}-{tau}-{hit}-{when}",
    )


def run(rule, tau, hit, when=None):
    return execute(**setup(rule, tau, hit, when))


def mixed():
    args = setup("T", 0, False, 0)
    args["source"].first["p", ""] = [("a", 900)]
    natural = execute(**args)
    start = next(x for x in natural["events"] if x["event"] == "begin")
    return natural, execute(**args, plan=[control(start, "A")])


def report():
    def show(name, x):
        e = x["events"]
        print(
            name,
            e[-1]["t_us"],
            "".join(v["action"] for v in e if v["event"] == "begin"),
            [(v["stage"], v["t_us"], v["duration_us"]) for v in e if v["event"] == "start"],
        )

    for h in [True, False]:
        for tau in [0, 125]:
            for r in ["A", "L", "I", "T", "IT"]:
                show(f"{h}-{tau}-{r}", run(r, tau, h))
    for t, fees in [(18000, [0, 1000]), (11847, [124, 125, 126])]:
        for w in fees:
            show(f"{t}-{w}", run("IT", w, False, t))
    for name, x in zip(["T", "reversed"], mixed()):
        show(name, x)


if __name__ == "__main__":
    report()
