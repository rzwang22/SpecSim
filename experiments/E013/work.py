"""Immutable identities of the 40 fixed-action controls. No model imports."""

import json, gzip
from pathlib import Path
from hashlib import sha256
from itertools import groupby
from experiments.E012.codec import unpack, canonical

BASE = Path(__file__).resolve().parent
DATA = BASE.parents[1] / "results/E013"
E12 = DATA.parent / "E012"
CODES = json.loads((BASE.parent / "E012/codes.json").read_bytes())["prompts"]
NAMES = ["ar_single", "root_only", "efficiency", "tree_guard", "deadline_tree"]
FLOWS = [f"S{i:02}" for i in range(1, 9)]


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def dump(p, obj):
    with p.open("x") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n")


def save(p, items):
    with (
        p.open("xb") as f,
        gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0, compresslevel=9) as z,
    ):
        for r in items:
            z.write((canonical(r) + "\n").encode())


def read(p):
    with gzip.open(p, "rt") as f:
        return list(map(json.loads, f))


def member(who, prefix, paths=()):
    return dict(id=who, prefix=prefix, x=CODES[who]["ids"] + prefix, paths=list(paths))


def extract():
    from experiments.E012.matrix import configs, TRACE
    from specsim.forest_plan import normalize, plans
    from specsim.online import simulate

    for flow, cfg in configs(TRACE, "prob"):
        for t, kw in plans(normalize(canonical(cfg))):
            if (t["model"], t["objective"], t["rule"]) != ("fixed", "tiered", "deadline") or t[
                "policy"
            ] not in NAMES:
                continue
            events = simulate(**kw)
            for j, group in groupby(events, key=lambda e: e["step"]):
                if not j:
                    continue
                part = list(group)
                v = next(e for e in part if e["event"] == "start" and e["stage"] == "V")
                batch = []
                for slot in v["inputs"]:
                    rid = slot["request_id"]
                    own = [e for e in part if e.get("request_id") == rid]
                    pre = unpack(slot["prefix"])

                    def rel(s, pre=pre):
                        ids = unpack(s)
                        assert ids[: len(pre)] == pre
                        return ids[len(pre) :]

                    m = member(rid, pre, [rel(s) for s in slot["paths"]])
                    answer = next(e for e in own if e["event"] == "verdict")
                    post = next(e for e in own if e["event"] == "commit")
                    batch.append(
                        dict(
                            m,
                            pool=[[rel(e["path"]), e["score"]] for e in own if e["event"] == "pending"],
                            delivered=rel(post["prefix"]),
                            accepted=len(answer["matched"]),
                            reason=answer["reason"],
                            stop=next((e["reason"] for e in own if e["event"] == "stop"), None),
                        )
                    )
                yield dict(
                    case=t["case_id"], step=j, flow=flow, policy=t["policy"], members=batch, L=v["rows"]
                )


if __name__ == "__main__":
    work = list(extract())
    save(DATA / "work.jsonl.gz", work)
    print(len(work), sum(a["L"] for a in work))
