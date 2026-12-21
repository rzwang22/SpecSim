"""Probe the accepted E011 protocol directly, including the two independent audits."""
import csv
import json
import sys
from pathlib import Path


def probe(name):
    path = Path(__file__).parents[1] / "E011/cases.json"
    c = next(x for x in json.loads(path.read_bytes())["cases"] if x["id"] == "joint")
    c.update(id=name, policies=["efficiency", "deadline_tree", "root_only"],
             rules=["fill", "deadline"], fixed=[])
    if name == "empty":
        c.update(requests=[], objectives={"base": {}})
    for r in c["requests"]:
        if name.startswith("zero") or name == "mixed" and r["id"] == "B":
            r.update(limit=0, private_target="", scores={}, drafts={},
                     arrival_us=64 if name == "zero_late" else 0)
        if name == "miss":
            c["objectives"]["base"][r["id"]]["first_budget_us"] = 1
    if name == "partial":
        c["rules"] = ["deadline"]
    if name == "subset":
        c["policies"] = ["deadline_tree"]
    if name == "multi":
        c["budgets"] = [3, 4]
    if name == "gap":
        c["requests"][0]["drafts"].pop("a")
        c["requests"][0]["scores"].pop("a")
    return {"version": 4, "cases": [c]}


def rows(folder, name="interaction"):
    with (folder / (name + ".csv")).open() as src:
        return list(csv.DictReader(src))


if __name__ == "__main__":
    from specsim.e011 import run, rebuild
    from experiments.E011.check import check

    out = Path(sys.argv[1])
    out.mkdir()
    for name in ("empty", "zero", "zero_late", "miss", "joint"):
        cfg, raw, replay = out / (name + ".json"), out / name, out / (name + "-replay")
        cfg.write_text(json.dumps(probe(name)))
        run(cfg, raw)
        rebuild(raw / "events.jsonl", replay)
        files = list(replay.glob("*.csv"))
        assert len(files) == 19 and all(p.read_bytes() == (raw/p.name).read_bytes() for p in files)
        print(name, "drain", sorted({r["drain_us"] for r in rows(raw, "runs")}),
              "pairs", sorted({r["valid_n"] for r in rows(raw, "pairs")}),
              "replay", len(files), rows(raw))
        try:
            check(cfg, raw)
        except ValueError as error:
            print(type(error).__name__, str(error))
