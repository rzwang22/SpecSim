"""Compare equivalent tariffs to real switch-1 runs, ignoring only new diagnostic fields."""

from copy import deepcopy
from experiments.E017.matrix import config as old_config
from specsim.switching import execute as old
from specsim.priced import execute, project
from .inputs import config, P


def run():
    n = 0
    for f in P["flows"]:
        for r in ["L", "IT", "A", "I", "T"]:
            for g in ["equal", "tiered"]:
                for t in (0, 500):
                    kw = old_config(("orig", "4902", t, f, g, r))
                    raw = execute(**config(f, r, 1994, 1994, t, term=g, case=kw["case"]))
                    if project(raw, kw["fees"]) != old(**kw):
                        raise ValueError((r, g, f, t))
                    n += 1
    print("switch-1 projections", n)
    args = config("S05", "IT", 1994, 1994, 0)
    log = execute(**args)["events"]
    for tag in ("target", "arrival", "W"):
        a = deepcopy(args)
        if tag == "target":
            p = a["requests"][0]
            p["private_target"] = chr(0xF0001) + p["private_target"][1:]
        if tag == "arrival":
            a["requests"][2]["arrival_us"] += 1
        if tag == "W":
            a["tau"] = 1
        x, y = next((x, y) for x, y in zip(log[1:], execute(**a)["events"][1:]) if x != y)
        print(tag, x["seq"], x["event"], x["t_us"], y["t_us"], [k for k in x if x[k] != y[k]])
        if x["event"] != {"target": "target_read", "arrival": "arrival", "W": "begin"}[tag]:
            raise ValueError(tag)


if __name__ == "__main__":
    run()
