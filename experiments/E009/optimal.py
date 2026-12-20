"""Offline FIFO single-token proof. Never imported by online admission code."""
from bisect import bisect_right
from functools import cache


def solve(case, ar):
    model, = case["models"]
    members = case["requests"]
    if not all(s["limit"] == 1 and s["method"] == "tree" and s["drafts"][""] == []
               and len(s["private_target"]) == 1 for s in members):
        raise ValueError("requires covered single-token empty trees")
    times = sorted(r["arrival_us"] for r in members)
    extra = 0 if ar else sum(case[s] for s in "dxy")

    def charge(n):
        if model["kind"] == "fixed":
            return model["us"] + extra
        size = next((b for b in model.get("buckets", []) if b >= n), None)
        return extra + model["a"] + (size or n)*model["b"] + (model.get("fallback_us",0) if size is None else 0)

    @cache
    def visit(i,t):
        if i == len(times):
            return t, (), ()
        s = max(t,times[i])
        u = min(case["m"], bisect_right(times,s)-i)
        options = []
        for n in range(1,u+1):
            end, _, suffix = visit(i+n,s+charge(n))
            options.append((end,n,(n,*suffix)))
        best, _, path = min(options)
        return best, tuple(n for end,n,_ in options if end==best), path

    minimum,first,path = visit(0,0)
    return dict(minimum=minimum, first=list(first), path=list(path))
