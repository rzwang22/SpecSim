"""Per-window T minus counterfactual harm. Never treat identities as independent draws."""

from collections import defaultdict, Counter
from fractions import Fraction as F
from .analysis import mean
from experiments.E023.integrity import check


def describe(entries):
    ordered = sorted(entries, key=lambda t: t[1])
    n = len(ordered)
    v = [t[1] for t in ordered]
    return dict(
        n=n,
        mean=mean(v),
        p95=v[(95 * n - 1) // 100],
        maximum=max(v),
        better=sum(t < 0 for t in v),
        worse=sum(t > 0 for t in v),
        tied=v.count(0),
        worst=ordered[-1][0],
    )


def summary(rows):
    check(rows, "empty people")
    result = {}
    for arm in "ILHCQ":
        cohort = {}
        for key in ["ttft", "response", "wait"]:
            delta = []
            idx = defaultdict(list)
            src = defaultdict(list)
            for uid, samples in rows:
                v = F(samples["T"][1][key]) - F(samples[arm][1][key])
                delta.append((uid, v))
                idx[uid[-2]].append(v)
                src[uid[-1]].append(v)
            for name, items in (
                ("occurrence", delta),
                ("person", [(i, mean(v)) for i, v in sorted(idx.items())]),
                ("source", [(i, mean(v)) for i, v in sorted(src.items())]),
            ):
                cohort.setdefault(name, {})[key] = describe(items)
        for kind in ("equal", "tiered"):
            changes = Counter(
                dict.fromkeys(
                    [
                        "new",
                        "rescued",
                        "both_late",
                        "both_met",
                        "net_tokens",
                        "same_count_exchange",
                        "late_T",
                        "late_X",
                    ],
                    0,
                )
            )
            events = []
            for uid, arms in rows:
                t = arms["T"][1][kind]
                x = arms[arm][1][kind]
                a, b = t["late"], x["late"]
                cat = "both_late" if a * b else "new" if a else "rescued" if b else "both_met"
                changes[cat] += 1
                changes["net_tokens"] += a - b
                changes["late_T"] += a
                changes["late_X"] += b
                changes["same_count_exchange"] += int(a == b and t["first"] != x["first"])
                if cat in ("new", "rescued"):
                    events.append([uid, cat, t, x])
            cohort[kind] = dict(changes, n=len(rows), events=events)
        result[arm] = cohort
    return result
