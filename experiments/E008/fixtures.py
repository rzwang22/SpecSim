"""Small synthetic inputs shared by regression probes and tests."""
import json
from pathlib import Path


def roots(name, time, text):
    return dict(id=name, arrival_us=time, limit=len(text), private_target=text, method="tree",
                drafts={text[:i]: [] for i in range(len(text))}, scores={})


def simple(requests, m=2, **overrides):
    case = dict(id="flow", requests=requests, m=m, d=2, x=0, y=0, budgets=[m],
                policies=["efficiency"], models=[dict(id="f", kind="fixed", us=5)])
    return case | overrides


def a1(shift=0):
    return simple([roots(k, t+shift, s) for k, t, s in
                   [("R", 0, "abc"), ("S", 2, "s"), ("T", 5, "tu"), ("U", 6, "u"), ("P", 30, "p")]])


def raw(*cases):
    return json.dumps(dict(cases=cases), ensure_ascii=False).encode()


def inputs(file="cases"):
    return json.loads(Path("experiments/E008", file+".json").read_bytes())["cases"]
