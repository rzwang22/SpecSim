"""Second calculation of E025's paired groups, from the three audited journals."""

from itertools import product
from pathlib import Path

from experiments.E023.integrity import check, exact, same

GROUPS = "all cold resume mixed refill retire inflate shrink equal".split()


def classify(root):
    """Assign groups by request identity, never by slot or plan index."""
    labels = {}
    for stream in exact(root / "paths.gz", 24):
        r, f = stream["rule"], stream["flow"]
        schedule = stream["rounds"]
        populations = [set()] + [set(v["members"]) for v in schedule] + [set()]
        for j, step in enumerate(schedule, 1):
            key = r, f, j
            same(step["step"], j, str(key))
            prev, now, after = populations[j - 1 : j + 2]
            check(key not in labels and 0 < len(now) == len(step["members"]), key)
            repeated = len(prev & now)
            label = (
                "cold" if j == 1 else "resume" if repeated == len(now)
                else "mixed" if repeated else "refill"
            )
            labels[key] = {"all", label}
            if now - after:
                labels[key].add("retire")

    shrink = {}
    for row in exact(root / "rounds.gz", len(labels)):
        key = row["rule"], row["flow"], row["step"]
        check(type(key[2]) is int and key in labels and key not in shrink, key)
        a = row["shape"]
        change = a["rect_k"] - a["rect_u"]
        labels[key].add("inflate" if change > 0 else "shrink" if change < 0 else "equal")
        shrink[key] = a["k"] < a["u"], a["padded_k"] < a["padded_u"]
    return labels, shrink


def validate(root: Path, x: dict):
    labels, shrink = classify(root)
    windows = {key: {} for key in labels}
    worst = {}
    panel = set(product(range(1, 7), (0, 1)))
    for r, f, s, m, j, u, k, a, b in exact(root / "pairs.gz", len(labels) * len(panel), list):
        key = r, f, j
        check(all(type(v) is int for v in (s, m, j, u, k, a, b)), key)
        check(0 < a <= u and 0 < b <= k, key)
        check(key in labels and (s, m) in panel and (s, m) not in windows[key], key)
        wall, net = u - k, a - b
        windows[key][s, m] = wall, net
        if r not in worst or wall < worst[r]["wall_ns"]:
            worst[r] = dict(flow=f, round=j, s=s, m=m, wall_ns=wall, net_ns=net)

    # Accumulate at both resolutions. One step may lose on average even
    # when the majority of its paired observations are positive.
    same(sorted(x), ["A", "IT", "L"], "policies")
    for r in x:
        same(sorted(x[r]), sorted(GROUPS + ["worst"]), r)
        same(x[r]["worst"], worst[r], r + " worst")
        for group in GROUPS:
            keys = [key for key, tags in labels.items() if key[0] == r and group in tags]
            totals = [
                (sum(w for w, _ in windows[key].values()), sum(t for _, t in windows[key].values()))
                for key in keys
            ]
            lost = [(key, t) for key in keys for w, t in windows[key].values() if w < 0]
            expected = dict(
                n=sum(len(windows[key]) for key in keys),
                steps=len(keys),
                wall_ns=sum(w for w, _ in totals),
                net_ns=sum(t for _, t in totals),
                slower=len(lost),
                net_fast_total_slow=sum(t > 0 for _, t in lost),
                logical_less_slow=sum(shrink[key][0] for key, _ in lost),
                padded_less_slow=sum(shrink[key][1] for key, _ in lost),
                step_slower=sum(w < 0 for w, _ in totals),
                step_flip=sum(w < 0 < t for w, t in totals),
            )
            same(x[r][group], expected, f"{r}/{group}")
