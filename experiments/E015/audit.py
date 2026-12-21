"""Exact domains, all input-side cross-checks, no production imports."""

import sys, gzip, json
from pathlib import Path
from hashlib import sha256
from fractions import Fraction
from itertools import product, chain, combinations
from multiprocessing import Pool
from experiments.E014.reference import check, unique, same, rows, canon, estimate, band, original
from .reference import verify, digest
from .independent import validate, F, TR, HO, D, T, G, K, B, points, lower


def freeze(train):
    runs = unique((((r["d"], r["w"], r["f"]), r) for r in train), product(D, range(256), TR))
    masks = {}
    for d in D:
        costs = [sum(runs[d, w, i]["drain"] for i in TR) for w in range(256)]
        ties = [j for j, c in enumerate(costs) if c == min(costs)]
        w = min(ties, key=lambda j: (bin(j).count("1"), j))
        visits = [sum(runs[d, w, i]["visits"][b] for i in TR) for b in range(8)]
        masks[str(d)] = dict(
            total=costs[w],
            ties=len(ties),
            mask=w,
            static="S" if costs[-1] < costs[0] else "A",
            visits=visits,
            unused=[j for j, n in enumerate(visits) if not n],
        )
    return masks


def compare(x, y):
    left, right = x["people"], y["people"]
    return dict(
        drain=x["drain"] - y["drain"],
        saved=sorted(set(x["ok"]) - set(y["ok"])),
        lost=sorted(set(y["ok"]) - set(x["ok"])),
        faster=sorted(i for i in left if left[i]["response"] < right[i]["response"]),
        slower=sorted(i for i in left if left[i]["response"] > right[i]["response"]),
    )


def summary(index):
    result = []
    for d, t, r, part in product(D, T, K, ("train", "hold", "all")):
        flow = {"hold": HO, "train": TR, "all": F}[part]
        item = dict(d=d, t=t, r=r, part=part, n=len(flow))
        cells = [index[0, d, "equal", i, t, r] for i in flow]
        for k in ("drain", "R", "J", "B0", "switches"):
            item[k] = sum(x[k] for x in cells)
        a = item["B0"] - item["drain"]
        b = item["B0"] - item["R"]
        item.update(gain=a, room=b, ratio=str(Fraction(a, b)) if b else None)
        for name in ("A", "S", "B0", "static"):
            signs = []
            for i, x in zip(flow, cells):
                other = x["static"] if name == "static" else name
                ref = x["B0"] if other == "B0" else index[0, d, "equal", i, t, other]["drain"]
                signs.append((x["drain"] > ref) - (x["drain"] < ref))
            item[name] = [[i for i, s in zip(flow, signs) if s == v] for v in (-1, 0, 1)]
        result.append(item)
    return result


def publication(root, online, masks):
    train = rows(root / "training.gz")
    same(masks, freeze(train), "tie and mask")
    domain = list(
        chain(product([0], D, G, F, T, K), product(B, (3000, 4902), ["tiered"], HO, [0], K[:3]))
    )
    items = unique(((tuple(v["key"]), v) for v in online), domain)
    for (b, d, g, f, t, r), v in items.items():
        check(
            set(v)
            == set(
                "case key w split jobs events sha people drain modes visits unused switches calls busy hits ok wait path ttft response vs".split()
            )
            | (set() if b else {"R", "J", "B0", "static", "gap"}),
            "columns",
        )
    for (b, d, g, f, t, r), v in items.items():
        check(v["split"] == ("train" if f in TR else "hold"), "partition")
        check(v["w"] == (masks[str(d)]["mask"] if r == "mask" else 0), "frozen")
        same(v["vs"], {a: compare(v, items[b, d, g, f, t, a]) for a in K[:3]}, "patient")
    cert = validate(rows(root / "bounds.gz"))
    for (b, d, g, f, t, r), v in items.items():
        if b:
            continue
        for a in "RJ":
            same(v[a], lower(cert[a, f, d], t)[0], "bound")
        same(
            [v["B0"], v["gap"], v["static"]],
            [cert["R", f, d]["B"][0], v["drain"] - v["B0"], masks[str(d)]["static"]],
            "static",
        )
    same(rows(root / "groups.gz"), summary(items), "fractions")
    extra = rows(root / "extra.gz")
    forced = []
    for split, s in ((TR, -1), (HO, 1)):
        f = next(
            (i for i in split if s * items[0, 3000, "equal", i, 0, "mask"]["vs"]["A"]["drain"] > 0),
            None,
        )
        if f:
            forced.append(f)
    same(
        [a["key"] for a in extra],
        [(0, 3000, "equal", f, t, "mask") for f, t in product(TR, (67, 68))]
        + [(0, 3000, "equal", f, 0, "mask") for f in forced],
        "extra",
    )
    for v in extra:
        _, d, g, f, t, r = v["key"]
        same(v["w"], masks["3000"]["mask"], "fixed")
        if not t:
            same(v["vs"], {m: compare(v, items[0, d, g, f, 0, m]) for m in ("A", "mask")}, "flip")
    conflicts = []
    for d, t in product(D, T):
        seen = {}
        for f in F:
            c = cert["R", f, d]
            width = max(original()[1][f + s] for s in "AB")
            actions = [
                a
                for a, values in c["first"].items()
                if min(x + j * t for j, x in enumerate(values) if x is not None) == lower(c, t)[0]
            ]
            seen[f] = 4 + band(width), actions
        for i, j in combinations(F, 2):
            p, a = seen[i]
            q, y = seen[j]
            if p == q and not set(a) & set(y):
                conflicts.append([d, t, p, i, a, j, y])
    same(json.loads((root / "conflicts.json").read_bytes()), conflicts, "first")
    sha = digest([train, masks, estimate(0)])
    same(
        json.loads((root / "isolation.json").read_bytes()),
        [dict(change=k, rows=len(train), sha=sha) for k in ("inflate", "replace")],
        "leakage",
    )
    return train, cert, extra


def readraw(root, key):
    buf = gzip.decompress((root / "raw" / (key + ".gz")).read_bytes())
    return json.loads(buf), sha256(buf).hexdigest()


def inspect(root, record, case, k, w, offline, flip):
    raw, sha = readraw(root, case)
    found = verify(k, w, raw, case, offline, flip)
    base = dict(case=case, events=len(raw["events"]), sha=sha, jobs=len(raw["registrations"]))
    b, d, g, f, t, r = k
    if offline:
        base.update(drain=found["drain"], ok=found["ok"], receipts=len(raw["plan"]["actions"]))
    elif case.startswith("train/"):
        base.update(d=d, w=w, f=f, **{s: found[s] for s in ("modes", "visits", "drain", "busy")})
    else:
        base.update(found, key=k, w=w, split="train" if f in TR else "hold")
        if flip:
            base["control"] = raw["plan"]["actions"][0]
        if flip or case.startswith("online/") and t not in (67, 68):
            base["vs"] = record["vs"]  # checked against other rows by publication()
            if not flip and not b:
                for s in ("B0", "R", "J", "static", "gap"):
                    base[s] = record[s]
    same(record, base, case)
    return dict(group=case.split("/")[0], jobs=base["jobs"], events=base["events"], **found["busy"])


def tasks(root):
    load = lambda n: rows(root / (n + ".gz"))
    online = load("online")
    train, cert, extra = publication(root, online, json.loads((root / "masks.json").read_bytes()))
    for row in train:
        d, w, f = row["d"], row["w"], row["f"]
        yield root, row, f"train/{d}-{w}-{f}", (0, d, "equal", f, 0, "mask"), w, None, False
    for row in online + extra:
        k = tuple(row["key"])
        flip = "control" in row
        case = "flip/" + k[3] if flip else "online/" + "-".join(map(str, k))
        yield root, row, case, k, row["w"], None, flip
    for (dom, f, d), c in cert.items():
        for t, w in zip(points(dom, f, d), c["proofs"], strict=True):
            yield (
                root,
                w,
                w["case"],
                (0, d, "equal", f, t if type(t) == int else 0, "A"),
                0,
                (dom, lower(c, t)[1]),
                False,
            )


def audit(root):
    scans = list(tasks(root))
    unique(
        ((v[2], 1) for v in scans),
        [str(p.relative_to(root / "raw"))[:-3] for p in (root / "raw").rglob("*.gz")],
    )
    with Pool(5) as pool:
        stats = pool.starmap(inspect, scans)
    for group in ("train", "online", "flip", "offline"):
        part = [x for x in stats if x["group"] == group]
        print(group, len(part), {k: sum(x[k] for x in part) for k in ("jobs", "events", "D", "V", "W")})
    print("input audit", len(stats))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
