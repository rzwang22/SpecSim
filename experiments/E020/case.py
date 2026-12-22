"""Short no-model check, including a complete new CPU snapshot and synthetic switch controls."""

from .matrix import trial
from .plan import check
from .bounds import study
from .actual import FLOW, snapshot, rows
from .oracle import verify, same
from experiments.E018.event_check import inspect


def main():
    check()
    for t in [750, 800]:
        for k in ["R0", "R+", "S"]:
            margin = []
            for b in range(19001, 19004):
                diff = 0
                for i in range(1, 9):
                    for arm, sign in [("L", -1), ("IT", 1)]:
                        raw, x = trial(f"N0{i}", arm, (k, b), t)
                        name = raw["events"][0]["case_id"]
                        same(x, inspect(raw, {}), name)
                        same(x, verify(name, raw, study()["prices"]), name)
                        diff += sign * x["ticks"]
                margin.append(diff)
            print(t, k, margin)
    for z, records in snapshot(FLOW / "cpu"):
        print("real", z["seed"], len(records), sum(len(x["jobs"]) for x in records))


if __name__ == "__main__":
    main()
