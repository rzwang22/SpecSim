"""Paired step windows. Keep denominators for observed pairs and physical steps separate."""

from collections import defaultdict
from experiments.E023.integrity import exact, check, wire
from .origin import RULES
from .views_ref import validate


def classify(steps, step, shape):
    live = set(steps[step - 1]["members"])
    prev = set(steps[step - 2]["members"]) if step > 1 else set()
    later = set(steps[step]["members"]) if step < len(steps) else set()
    start = "cold" if step == 1 else "resume" if live <= prev else "mixed" if live & prev else "refill"
    a, b = shape["rect_u"], shape["rect_k"]
    return ["all", start, "inflate" if a < b else "equal" if a == b else "shrink"] + (
        ["retire"] if live - later else []
    )


def rows(root):
    plans = {(p["rule"], p["flow"]): p["rounds"] for p in exact(root / "paths.gz", 24)}
    pairs = defaultdict(list)
    for r, f, s, m, j, u, k, v, w in exact(root / "pairs.gz", 5544, list):
        pairs[r, f, j].append(dict(flow=f, round=j, s=s, m=m, wall_ns=u - k, net_ns=v - w))
    for x in exact(root / "rounds.gz", 462):
        r, f, j = (x[k] for k in ("rule", "flow", "step"))
        sh = x["shape"]
        sample = pairs.pop((r, f, j))
        check(len(sample) == 12, "incomplete group")
        yield r, f, j, sh, sample, classify(plans[r, f], j, sh)
    check(not pairs, "extra groups")


def render(root):
    out = {}
    for r in RULES:
        out[r] = {
            g: dict(
                n=0,
                steps=0,
                wall_ns=0,
                net_ns=0,
                slower=0,
                net_fast_total_slow=0,
                logical_less_slow=0,
                padded_less_slow=0,
                step_slower=0,
                step_flip=0,
            )
            for g in "all cold resume mixed refill retire inflate shrink equal".split()
        }
    for r, f, j, z, obs, groups in rows(root):
        for t in obs:

            def order(a):
                return a["wall_ns"], a["flow"], a["s"], a["m"], a["round"]

            if "worst" not in out[r] or order(t) < order(out[r]["worst"]):
                out[r]["worst"] = t
        for g in groups:
            count = out[r][g]
            wall = net = 0
            for a in obs:
                w, n = a["wall_ns"], a["net_ns"]
                wall += w
                net += n
                count["n"] += 1
                count["slower"] += int(w < 0)
                count["net_fast_total_slow"] += int(w < 0 < n)
                count["logical_less_slow"] += int(z["k"] < z["u"] and w < 0)
                count["padded_less_slow"] += int(z["padded_k"] < z["padded_u"] and w < 0)
            count["steps"] += 1
            count["wall_ns"] += wall
            count["net_ns"] += net
            count["step_slower"] += int(wall < 0)
            count["step_flip"] += int(wall < 0 < net)
    return out


def save(root):
    stats = render(root)
    validate(root, stats)
    (root / "groups.json").write_bytes(wire(stats) + b"\n")
    details = [
        "rule flow step classes logical_U logical_K padded_U padded_K rect_U rect_K sum_wall_UminusK_ns sum_net_UminusK_ns slower_pairs flip_pairs worst_pair_ns".replace(
            " ", "\t"
        )
    ]
    for r, f, j, z, obs, groups in rows(root):
        a = [v["wall_ns"] for v in obs]
        b = [v["net_ns"] for v in obs]
        fields = [
            r,
            f,
            j,
            ",".join(groups[1:]),
            *(z[k] for k in ("u", "k", "padded_u", "padded_k", "rect_u", "rect_k")),
            sum(a),
            sum(b),
            sum(v < 0 for v in a),
            sum(v < 0 < w for v, w in zip(a, b)),
            min(a),
        ]
        details.append("\t".join(map(str, fields)))
    (root / "steps.tsv").write_text("\n".join(details) + "\n")
    return stats
