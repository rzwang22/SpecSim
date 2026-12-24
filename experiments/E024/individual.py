"""Reference grouping, recomputing deadlines directly from delivery stamps."""

from fractions import Fraction as F
from collections import Counter
from experiments.E023.audit import timing
from experiments.E023.integrity import same, check


def verify_person(v, x, k):
    same(timing(x, k), v, "first miss")


def summary(rows):
    check(len(rows) > 0, "no requests")
    out = {}
    for a in ("I", "L", "H", "C", "Q"):
        result = {}
        items = [(id, r["T"][1], r[a][1]) for id, r in rows]
        for level, j in (("source", 5), ("person", 4), ("occurrence", None)):
            result[level] = {}
            for field in ["wait", "response", "ttft"]:
                sums = Counter()
                n = Counter()
                for identity, u, v in items:
                    index = tuple(identity) if j is None else identity[j]
                    sums[index] += F(u[field]) - F(v[field])
                    n[index] += 1
                keys = list(n) if j is None else sorted(n)
                ds = [sums[k] / n[k] for k in keys]
                m = len(ds)
                high = max(ds)
                worst = keys[-1 - ds[::-1].index(high)]
                result[level][field] = dict(
                    n=m,
                    worst=list(worst) if j is None else worst,
                    better=len([v for v in ds if v < 0]),
                    worse=len([v for v in ds if v > 0]),
                    tied=ds.count(0),
                    mean=sum(ds) / m,
                    maximum=high,
                    p95=sorted(ds)[(m * 19 + 19) // 20 - 1],
                )
        for d in ["equal", "tiered"]:
            pairs = [(who, t[d], x[d]) for who, t, x in items]
            ids = [
                [k, ("new" if t["late"] else "rescued"), t, x]
                for k, t, x in pairs
                if bool(t["late"]) != bool(x["late"])
            ]
            t_count = sum(t["late"] for _, t, x in pairs)
            x_count = sum(x["late"] for _, t, x in pairs)
            result[d] = dict(
                events=ids,
                late_T=t_count,
                late_X=x_count,
                net_tokens=t_count - x_count,
                n=len(items),
                same_count_exchange=sum(
                    x["late"] == t["late"] and x["first"] != t["first"] for _, t, x in pairs
                ),
                new=sum(v[1] == "new" for v in ids),
                rescued=sum(v[1] == "rescued" for v in ids),
                both_met=sum(not (x["late"] or t["late"]) for _, t, x in pairs),
                both_late=sum(min(t["late"], x["late"]) > 0 for _, t, x in pairs),
            )
        out[a] = result
    return out
