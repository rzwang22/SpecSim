"""Deployment evaluation. Load a frozen mask, never train in the online controller."""

import gzip, json, sys
from fractions import Fraction
from itertools import product, chain, combinations
from multiprocessing import Pool
from pathlib import Path
from hashlib import sha256
from experiments.E013.work import read, dump, save
from specsim.outcomes import outcomes
from .inputs import FLOWS, DS, TERMS, RULES, TRAIN, HOLD, BLOCKS, TAUS, arguments, run, canonical
from .bounds import envelope


def ratio(num, den):
    return str(Fraction(num, den)) if den else None


def cases():
    return chain(
        product([0], DS, TERMS, FLOWS, TAUS, RULES),
        product(BLOCKS, [3000, 4902], ["tiered"], HOLD, [0], RULES[:3]),
    )


def name(k):
    return "online/" + "-".join(map(str, k))


def stats(log):
    facts = outcomes(log)
    persons = facts["people"]
    if facts["n"]["complete"] != 4:
        raise ValueError("invalid denominator")
    paid = [e for e in log if e["event"] == "start"]
    route = [e for e in log if e["event"] == "route"]
    bands = [e["band"] for e in route]
    modes = "".join(e["chosen"] for e in route)
    visits = [bands.count(b) for b in range(8)]
    switches = sum(a != b for a, b in zip(modes, modes[1:]))
    calls = {s: sum(e["stage"] == s for e in paid) for s in "DVW"}
    busy = {s: sum(e["duration_us"] for e in paid if e["stage"] == s) for s in "DVW"}
    if (
        calls["D"] != modes.count("S")
        or calls["V"] != len(modes)
        or sum(busy.values()) != facts["physical"]
        or busy["W"] != log[0]["routing"]["tau"] * switches
    ):
        raise ValueError("physical")
    start = {}
    path = []
    for e in log:
        i = e["request_id"]
        if e["event"] == "arrival":
            start[i] = e["t_us"]
        if e["event"] == "admit":
            persons[i]["wait"] = e["t_us"] - start[i]
        if e["event"] == "start" and e["stage"] == "V":
            path.append([[m["request_id"], m["prefix"], m["paths"]] for m in e["inputs"]])
    result = dict(
        people=persons,
        drain=facts["physical"],
        modes=modes,
        visits=visits,
        unused=[i for i, v in enumerate(visits) if not v],
        switches=switches,
        calls=calls,
        busy=busy,
        hits=sum(e["event"] == "accept" for e in log),
        ok=sorted(i for i, p in persons.items() if p["state"] == "pass"),
        wait=max(p["wait"] for p in persons.values()),
        path=sha256(canonical(path).encode()).hexdigest(),
    )
    for field in ("ttft", "response"):
        vs = [p[field] for p in persons.values()]
        result[field] = [sum(vs) / len(vs), max(vs)]
    return result


def evaluate(k, w, out, flip=None):
    b, d, g, f, t, r = k
    key = name(k) if not flip else f"flip/{f}"
    raw, index = run(arguments(key, f, d, t, g, r, w, b), out, flip)
    return dict(index, key=k, w=w, split="train" if f in TRAIN else "hold", **stats(raw["events"]))


def raw(out, key):
    return json.loads(gzip.decompress((out / "raw" / (key + ".gz")).read_bytes()))


def project(old, current, r):
    def view(log):
        for e in log:
            if e["event"] == "route":
                continue
            row = e.copy()
            row.pop("seq")
            row.pop("case_id")
            if row["event"] == "scenario":
                yield {k: row[k] for k in ("context", "m", "t_us")}
                continue
            if row["event"] == "decision":
                if row["a"] != row["u"]:
                    raise ValueError("not fill")
                row.pop("offers")
                row.pop("rule")
            if row["event"] == "arrival" and r == "A":
                row.pop("phase_cap", None)
                row.pop("goal", None)
            yield row

    if old["registrations"] != current["registrations"]:
        raise ValueError("registration")
    n = 0
    for a, b in zip(view(old["events"]), view(current["events"]), strict=True):
        if a != b:
            raise ValueError((n, a["event"], [k for k in set(a) | set(b) if a.get(k) != b.get(k)]))
        n += 1
    return n


def diff(row, base):
    delta = lambda k: [
        i
        for i in row["people"]
        if (row["people"][i]["response"] - base["people"][i]["response"]) * k > 0
    ]
    return dict(
        drain=row["drain"] - base["drain"],
        faster=sorted(delta(-1)),
        slower=sorted(delta(1)),
        saved=sorted(set(row["ok"]) - set(base["ok"])),
        lost=sorted(set(base["ok"]) - set(row["ok"])),
    )


def decorate(rows, cert, masks):
    idx = {tuple(x["key"]): x for x in rows}
    if len(idx) != len(rows) or set(idx) != set(cases()):
        raise ValueError("case domain")
    for (b, d, g, f, t, r), v in idx.items():
        v["vs"] = {m: diff(v, idx[b, d, g, f, t, m]) for m in ("A", "S", "mask")}
        if b:
            continue
        base = idx[0, d, "equal", f, 0, r]
        if (
            any(v[key] != base[key] for key in ("modes", "path", "hits"))
            or v["drain"] != base["drain"] + base["switches"] * t
        ):
            raise ValueError("trajectory")
        if [p["response"] for p in v["people"].values()] != [
            p["response"] for p in idx[0, d, "equal", f, t, r]["people"].values()
        ]:
            raise ValueError("deadlines")
        levels = {a: envelope(cert[a, f, d], t)["ticks"] for a in "RJ"}
        ref = cert["R", f, d]["B"][0]
        if levels["R"] > v["drain"] or levels["J"] > levels["R"]:
            raise ValueError("bounds")
        v.update(levels, B0=ref, static=masks[str(d)]["static"], gap=v["drain"] - ref)
    return idx


def aggregate(idx):
    for d, t, r, part in product(DS, TAUS, RULES, ("train", "hold", "all")):
        flows = dict(train=TRAIN, hold=HOLD, all=FLOWS)[part]
        rs = {f: idx[0, d, "equal", f, t, r] for f in flows}
        total = lambda k: sum(x[k] for x in rs.values())
        a = total("B0") - total("drain")
        b = total("B0") - total("R")
        row = dict(
            d=d,
            t=t,
            r=r,
            part=part,
            n=len(rs),
            gain=a,
            room=b,
            ratio=ratio(a, b),
            **{k: total(k) for k in ("drain", "R", "J", "B0", "switches")},
        )
        for m in ("A", "S", "B0", "static"):
            groups = [[], [], []]
            for f, x in rs.items():
                delta = x["gap"] if m == "B0" else x["vs"][x["static"] if m == "static" else m]["drain"]
                groups[1 + (delta > 0) - (delta < 0)].append(f)
            row[m] = groups
        yield row


def conflicts(cert):
    for d, t in product(DS, TAUS):
        first = {}
        for f in FLOWS:
            c = cert["R", f, d]
            v = envelope(c, t)["ticks"]
            arg = arguments("public", f, d)
            h = max(x["prompt_tokens"] for x in arg["requests"][:2])
            first[f] = (
                4 + min(3, (h - 1) // 8),
                [
                    a
                    for a, x in c["first"].items()
                    if any(z is not None and z + t * j == v for j, z in enumerate(x))
                ],
            )
        for f, g in combinations(FLOWS, 2):
            b, u = first[f]
            y, v = first[g]
            if b == y and set(u).isdisjoint(v):
                yield [d, t, b, f, u, g, v]


def produce(out, legacy):
    masks = json.loads((out / "masks.json").read_bytes())
    cert = {(c["domain"], c["flow"], c["d"]): c for c in read(out / "bounds.gz")}
    with Pool(4) as pool:
        rows = pool.starmap(
            evaluate, [(k, masks[str(k[1])]["mask"] if k[-1] == "mask" else 0, out) for k in cases()]
        )
    idx = decorate(rows, cert, masks)
    projection = []
    for d, g, f, r in product((2000, 4902), TERMS, FLOWS, ("A", "S")):
        key = idx[0, d, g, f, 0, r]["case"]
        old = raw(legacy, f"0-{d}-{g}-Y-{f}-" + ("fill" if r == "A" else "tree_rate"))
        projection.append(
            [key, project(old, raw(out, key), r), sum(e["event"] == "decision" for e in old["events"])]
        )
    extra = [
        evaluate((0, 3000, "equal", f, t, "mask"), masks["3000"]["mask"], out)
        for f, t in product(TRAIN, (67, 68))
    ]
    for flows, sign in ((TRAIN, -1), (HOLD, 1)):
        for f in flows:
            v = idx[0, 3000, "equal", f, 0, "mask"]
            if sign * v["vs"]["A"]["drain"] <= 0:
                continue
            e = next(
                e for e in raw(out, v["case"])["events"] if e["event"] == "route" and e["chosen"] == "S"
            )
            op = dict(step=e["step"], stage="mode", action="A", members=e["group"], roots=e["prefixes"])
            alt = evaluate(v["key"], v["w"], out, [op])
            alt.update(
                control=op, vs={k: diff(alt, idx[0, 3000, "equal", f, 0, k]) for k in ("mask", "A")}
            )
            extra.append(alt)
            break
    save(out / "online.gz", rows)
    save(out / "extra.gz", extra)
    save(out / "groups.gz", aggregate(idx))
    dump(out / "projection.json", projection)
    dump(out / "conflicts.json", list(conflicts(cert)))
    print(
        len(rows),
        len(extra),
        len(projection),
        sum(r[1] for r in projection),
        len(set(r["modes"] for r in rows[:1024])),
    )
    for d, split in product(DS, (TRAIN, HOLD)):
        print(
            d,
            split[0],
            *[sum(idx[0, d, "equal", f, 0, r]["drain"] for f in split) for r in RULES],
            sum(idx[0, d, "equal", f, 0, "mask"]["switches"] for f in split),
        )


if __name__ == "__main__":
    produce(*map(Path, sys.argv[1:]))
