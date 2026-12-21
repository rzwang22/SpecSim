"""Short live engine review. Includes a paired low-price forced branch."""

from .matrix import trial, flips, PLAN
from .reference import verify, same
from specsim.staged_replay import replay
from experiments.E012.codec import unpack


def example(key):
    raw, row = trial(key)
    same(verify(key, raw)[0], row, "input")
    same(replay(raw["events"]), row, "events")
    return raw, row


if __name__ == "__main__":
    for family in ["4902", "2000"]:
        for flow in sorted(PLAN["train"] + PLAN["hold"]):
            key = (family, flow, "equal", "U")
            raw, row = example(key)
            _, l = example((*key[:-1], "L"))
            if family == "4902":
                print(flow, row["ticks"], l["ticks"])
                for e in raw["events"]:
                    if e["event"] == "begin":
                        roots = {x["request_id"]: len(x["root"]) for x in e["frozen"]}
                    if e["event"] == "extension" and e["action"]:
                        print("D2", e["step"], e["t_us"], e["shallow"]["N"], e["upper"])
                    if e["event"] == "select" and e["rho2"]:
                        print("full", e["rho2"], [unpack(p[roots[i] :]) for i, p in e["winner"]["ids"]])
            elif row["ticks"] > l["ticks"]:
                print("negative", flow, row["ticks"], l["ticks"])
    key = ("2000", "S01", "equal", "U")
    raw, row = example(key)
    for flip, x in flips(key, raw):
        plan = flip["plan"][0]
        same(verify(key, flip, plan["case"], flip=plan["step"])[0], x, "flip")
        print(plan["case"], x["people"]["S01C"]["response"])
    for p in PLAN["actual"]:
        print(
            p,
            sum(
                example(("scan" + str(p), f, "equal", "L"))[1]["ticks"]
                for f in PLAN["train"] + PLAN["hold"]
            ),
        )
