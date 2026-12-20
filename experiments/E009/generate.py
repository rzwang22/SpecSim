"""Frozen synthetic plans, generated offline. One AR per flow, rate and rule."""
import json
from itertools import product
from pathlib import Path

BASE = Path(__file__).resolve().parent
GROUPS = ("c1", "c2", "c3", "c4", "c5")


def old(name):
    return json.loads((BASE.parent/"E008"/(name+".json")).read_bytes())["cases"]


def plan(cases, m=9):
    return dict(version=2, cases=cases,
                rules=["fill", *({"cap": c} for c in range(1,m)), "split", "split_guard"])


def member(key, at=0, target="z"):
    roots = [target[:i] for i in range(len(target))]
    return dict(id=key, arrival_us=at, limit=len(target), private_target=target,
                method="tree", drafts={r: [] for r in roots}, scores={r: [] for r in roots})


def flow(name, requests, policies=("efficiency","trim")):
    return dict(id=name, m=9, budgets=[9], d=2, x=0, y=0, policies=list(policies),
                models=[dict(id="base",kind="bucket",a=1,b=2,buckets=[1,2,4,8,16],fallback_us=3)],
                requests=requests)


def matrix():
    c1 = [dict(case, policies=["efficiency","trim"]) for case in old("cases")]
    c2 = []
    for h,k,t in product((4,5,6,8),(1,5,8),(10,11,12,16,20)):
        req = [member(f"R{i}", 0 if i<h else t) for i in range(h+k)]
        policies = ["efficiency","trim"] if (h,k,t)==(5,8,12) else ["efficiency"]
        c2.append(flow(f"wave-{h}-{k}-{t}", req, policies))
    c3 = []
    for text in ("ab","xb"):
        a = dict(member("A",target=text), budget=2, depth=1,
                 drafts={"":["a"],"a":[],"x":[]}, scores={"":[["a",900]],"a":[],"x":[]})
        c3.append(flow("tree-"+text,[a]+[member(f"L{i}") for i in range(8)]))
    c4 = [flow("long", [member(f"R{i}", target="abc") for i in range(8)]+[member("L",19)])]
    return dict(c1=plan(c1), c2=plan(c2), c3=plan(c3), c4=plan(c4), c5=plan(old("mixed"),4))


def write(directory):
    for group, value in matrix().items():
        (directory/(group+".json")).write_text(json.dumps(value, ensure_ascii=False,
            sort_keys=True, separators=(",",":"))+"\n",encoding="utf-8")


if __name__ == "__main__":
    import sys
    write(Path(sys.argv[1]))
