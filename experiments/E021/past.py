"""Retrospective arithmetic only. Never supply outcomes to routing."""

from fractions import Fraction as Q
from functools import cache
from itertools import product
from experiments.E013.work import read, save, dump
from experiments.E020.actual import snapshot, FLOW
from .mapping import freeze, ROOT, N, ARMS, digest
from .scoring import compare


def wire(x):
    if isinstance(x, dict):
        return {str(k): wire(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return list(map(wire, x))
    return str(x) if isinstance(x, Q) else x


@cache
def prompts():
    return {x["id"]: x["ids"] for x in read(FLOW.parent / "E019/trace.gz")}


def jobs(x):
    prefix = {i: ids.copy() for i, ids in prompts().items() if i in x["tokens"]}
    for j, r in enumerate(x["rounds"], 1):
        ids = [i for i in r["slots"] if i]
        for s, job in [("D1", r["d"]), ("V", r["v"])]:
            if job is None:
                continue
            paths = job.get("paths", [[] for _ in ids])
            k = digest(
                [
                    "pythia-e012-fp32-eager-noKV-layout13-v1",
                    s,
                    [[prefix[i], p] for i, p in zip(ids, paths, strict=True)],
                ]
            )
            yield j, s, k, job["ns"]["total"]
        for i, out in zip(ids, r["out"], strict=True):
            prefix[i].extend(out)


def deadlines(x, i, offset, terms):
    den = x["den"]
    gap = lambda t: Q((t - x["origin"]) * 5000, den) - offset
    times = list(map(gap, x["delivery"][i]))
    a, p = terms
    late = [max(0, t - a - j * p) for j, t in enumerate(times)]
    return dict(
        relative=times,
        ttft=times[0] if times else None,
        response=times[-1] if times else None,
        wait=gap(x["admit"][i]),
        late=late,
        first=next((n for n, v in enumerate(late, 1) if v), None),
    )


def flips(b, records, delta):
    ids = {(f, a, r): {(j, s): (k, u) for j, s, k, u in jobs(x)} for (f, a, r), x in records.items()}
    for (f, a, r), line in ids.items():
        if a == "A":
            continue
        sign = 1 if a == "IT" else -1
        for (j, s), (key, v) in line.items():
            other = ids[f, a, 1 - r].get((j, s))
            if not other or other[0] != key:
                raise ValueError(("unaligned", b, f, a, r, j, s, key))
            alt = delta + Q(sign * (other[1] - v), 2)
            yield [b, f, a, r, j, s, key, v, other[1], v - 2 * delta * sign, alt, alt * delta < 0]


@cache
def history():
    m = freeze()
    blocks = {}
    trials = []
    people = []
    for z, obs in snapshot(FLOW / "cpu"):
        b = z["seed"]
        records = {(x["flow"], x["arm"], x["rep"]): x for x in z["runs"]}
        if any(k[2] in ("visited", "output") for r in obs for k in r["bad"]):
            raise ValueError("unreliable history")
        t = {k: x["end"] - x["origin"] for k, x in records.items()}
        avg = {f: {a: Q(t[f, a, 0] + t[f, a, 1], 2) for a in ARMS} for f in N}
        cost = {a: sum(c[a] for c in avg.values()) for a in ARMS}
        per = {}
        for f, c in avg.items():
            pred = m["predictions"][f]
            chosen = c[m["two"][f]]
            per[f] = dict(
                c,
                contribution=c["IT"] - chosen,
                A_gain=chosen - c[m["three"][f]],
                loss=chosen - min(c["IT"], c["L"]),
                two=compare({a: pred[a] for a in ARMS[1:]}, {a: c[a] for a in ARMS[1:]}),
                three=compare(pred, c),
            )
        delta = cost["IT"] - cost["L"]
        M = sum(avg[f][m["two"][f]] for f in N)
        M3 = sum(avg[f][m["three"][f]] for f in N)
        enum = [
            sum(t[f, "IT", r] - t[f, "L", r] for f, r in zip(N, mask))
            for mask in product([0, 1], repeat=8)
        ]
        blocks[b] = dict(
            cost,
            M=M,
            M3=M3,
            by_flow=per,
            delta=delta,
            gain=min(cost["IT"], cost["L"]) - M,
            gain3=min(cost.values()) - M3,
            L_wins=sum(u > 0 for u in enum),
            split08=[sum(u > 0 for u in enum[k::2]) for k in [0, 1]],
            enumeration=enum,
        )
        trials.extend(flips(b, records, delta))
        for (f, a, r), x in records.items():
            for c, arrival, tier in zip(
                "ABCD", [0, 0, 6000, 11000], [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)]
            ):
                people.append(
                    [
                        b,
                        f + c,
                        a,
                        r,
                        deadlines(x, f + c, arrival, (14000, 6000)),
                        deadlines(x, f + c, arrival, tier),
                    ]
                )
    target = {(b, a, r): u for b, i, a, r, _, u in people if i == "N06A" and a != "A"}
    late = [
        sum(t > 0 for (b, a, r), u in target.items() if a == arm for t in u["late"])
        for arm in ("L", "IT")
    ]
    extra = sum(
        not target[b, "L", r]["first"] and bool(target[b, "IT", r]["first"])
        for b in blocks
        for r in [0, 1]
    )
    d = [x["delta"] for x in blocks.values()]
    return dict(
        blocks=blocks,
        people=people,
        trials=trials,
        N06A=[sum(len(u["late"]) for (b, a, r), u in target.items() if a == "L"), *late, extra],
        mean=sum(d) / 3,
        IT_loss=max(0, sum(d) / 3),
        oracle=sum(max(0, n) for n in d) / 3,
    )


def produce(out):
    dump(out / "mapping.json", freeze())
    data = history()
    save(out / "history.gz", [wire(data)])
    for b, v in data["blocks"].items():
        print(b, *[v[k] for k in ("delta", "gain", "gain3", "L_wins")], v["by_flow"]["N04"]["A_gain"])
    print("N06A", data["N06A"], "trials", len(data["trials"]))
    for line in data["trials"]:
        if line[-1]:
            print("flip", *line)


if __name__ == "__main__":
    produce(ROOT)
