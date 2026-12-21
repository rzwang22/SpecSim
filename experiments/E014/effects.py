"""Same-state substitutions, paired interventions, and historical fixed-price overlap."""

import sys, json
from pathlib import Path
from tempfile import TemporaryDirectory
from itertools import product, groupby
from experiments.E013.work import DATA, save, read, dump, canonical
from experiments.E012.codec import unpack
from specsim.forest import MemberTime, select_vectors
from specsim.context import fixed, Curve
from .matrix import cases, trial, starts, projected, label, rate, read_log, digest, T, PLAN
from .fit import train
from .support import assess
from .frozen import public


def decision(log, j):
    return next(e for e in log if e["event"] == "select" and e["step"] == j)["analysis"]


def frame(log, j, d):
    a = decision(log, j)
    slots = next(
        e["inputs"] for e in log if e["event"] == "start" and e["step"] == j and e["stage"] == "D"
    )
    batch = []
    people = []
    for rid in a["order"]:
        x = next(e for e in log if e["event"] == "arrival" and e["request_id"] == rid)
        root = next(m["prefix"] for m in slots if m["request_id"] == rid)
        f, p = x["first_budget_us"], x["period_us"]
        ok = True
        length = 0
        for e in log:
            if e["event"] == "commit" and e["request_id"] == rid and e["step"] < j:
                ok &= e["t_us"] <= x["t_us"] + f + p * length
                length = len(e["prefix"])
        assert length == len(root)
        people.append(MemberTime(rid, x["rank"], x["t_us"], f, p, length, ok))
        batch.append(
            dict(
                id=rid,
                prefix=unpack(root),
                pool=[
                    [unpack(e["path"][length:]), e["score"]]
                    for e in log
                    if e["event"] == "pending" and e["step"] == j and e["request_id"] == rid
                ],
            )
        )
    return public(batch, people, a["t0"], d)


def first(x, y, d, arm_price):
    def hist(log, j):
        return [
            e
            for e in projected(log)
            if e["step"] < j
            or (
                e["step"] == j
                and e["seq"] < next(z["seq"] for z in log if z["event"] == "select" and z["step"] == j)
            )
        ]

    for i, (u, v) in enumerate(zip(starts(x), starts(y)), 1):
        if u["inputs"] == v["inputs"]:
            continue
        pre = hist(x, i)
        if pre != hist(y, i):
            raise ValueError("different starting states")
        a, b = decision(x, i), decision(y, i)
        view = frame(x, i, d)
        ablation = {}
        for z in product([0, 1], repeat=3):
            c0 = (a, b)[z[0]]["C0"]
            g = (a, b)[z[1]]["g"]
            _, s = select_vectors(
                T, view, (fixed(), arm_price)[z[2]], tuple(a["H"]), base_override=(c0, g)
            )
            ablation["".join(map(str, z))] = dict(winner=s["winner"], reason=s["reason"], gap=s["gap"])
        assert ablation["000"]["winner"] == a["winner"] and ablation["111"]["winner"] == b["winner"]

        def step(log, v, r):
            following = [e for e in log if e["event"] == "start" and e["step"] == i + 1]
            return dict(
                C0=r["C0"],
                g=r["g"],
                H0=r["H0"],
                actual=v["execution"],
                release=v["t_us"] + v["duration_us"],
                roots={m["request_id"]: unpack(m["prefix"]) for m in following[0]["inputs"]}
                if following
                else {},
                delivered={
                    e["request_id"]: unpack("".join(e["tokens"]))
                    for e in log
                    if e["event"] == "commit" and e["step"] == i
                },
                arrivals=[
                    [e["request_id"], e["t_us"]]
                    for e in log
                    if e["event"] == "arrival" and e["step"] == i
                ],
                next_admit=[
                    e["admitted"] for e in log if e["event"] == "decision" and e["next_step"] == i + 1
                ],
            )

        return dict(
            step=i,
            common=digest(canonical(pre).encode()),
            prior=len(pre),
            t0=a["t0"],
            tD=a["t_D"],
            order=a["order"],
            H=a["H"],
            X=step(x, u, a),
            Y=step(y, v, b),
            variants=ablation,
        )
    assert list(projected(x)) == list(projected(y))
    return dict(step=None, common=digest(canonical(list(projected(x))).encode()))


def explain(root):
    tables = root / "tables"
    raw = root / "raw"
    audit = {}
    examples = []
    for d, g, f in product(PLAN["D"], PLAN["terms"], PLAN["flows"]):
        left, right = [read_log(raw, label((d, g, arm, f, T, 0))) for arm in "XY"]
        r = first(left["events"], right["events"], d, rate(0))
        audit[f"{d}/{g}/{f}"] = r
        if (d, g, f) in ((4902, "tiered", "S02"), (2000, "tiered", "S03")):
            j = r["step"]
            examples.extend([left, right])
            if j:
                chosen = r["variants"]["111"]["winner"]["ids"]
                ev, reg = trial(d, g, "X", f, T, force={j: chosen})
                assert starts(ev)[:j] == starts(right["events"])[:j]
                for e in ("commit", "sync", "decision"):
                    assert [x for x in ev if x["event"] == e and x["step"] <= j] == [
                        x for x in right["events"] if x["event"] == e and x["step"] <= j
                    ]
                examples.append(dict(events=ev, registrations=reg))
                r["forced_X"] = digest(canonical([ev, reg]).encode())
    save(tables / "effects.gz", sorted(audit.items()))
    save(tables / "examples.gz", examples)
    print(
        "First-action differences",
        sum(bool(t["step"]) for t in audit.values()),
        "of",
        len(audit),
        "example logs",
        len(examples),
    )


def regression(root, history):
    book = dict(read(root / "tables/ledger.gz"))
    for d, folder, n in ((4902, "priced/pooled", 112), (2000, "pre/2-5-scaled", 56)):
        old = history / folder / "raw"
        matches = 0
        with (old / "registrations.jsonl").open() as f:
            calls = {
                cid: [dict(t_us=r["t_us"], stage=r["stage"], work_id=r["work_id"]) for r in seq]
                for cid, seq in groupby(map(json.loads, f), key=lambda e: e["case_id"])
            }
        with (old / "events.jsonl").open() as f:
            for cid, events in groupby(map(json.loads, f), key=lambda e: e["case_id"]):
                tag, t = cid.split("#")
                flow, _, s, *_ = tag.split("-")
                term, rule = t.split("@")
                if rule != "deadline":
                    if s != "ar_single":
                        continue
                    s = rule
                key = label((d, term, "F", flow, s, 0))
                before = digest(canonical([list(projected(events)), calls[cid]]).encode())
                if before != book[key]["projected"]:
                    raise ValueError(("historical event difference", key))
                matches += 1
        assert matches == n
        print("F historical overlap", d, matches)


def isolate(root):
    ledger = dict(read(root / "tables/ledger.gz"))
    with TemporaryDirectory() as td:
        tmp = Path(td)
        for p in (DATA / "timing").iterdir():
            if p.stem.isdecimal():
                vals = read(p)
                for r in vals:
                    if not r[0].startswith("hold/"):
                        continue
                    cols = json.loads((DATA / "timing/meta.json").read_bytes())["columns"][
                        r[0].split("/")[1]
                    ]
                    for j, k in enumerate(cols, 1):
                        if not k.endswith(("calls", "head")):
                            r[j] *= 101
                save(tmp / p.name, vals)
            else:
                (tmp / p.name).symlink_to(p)
        curves = {}
        for k in [0, *PLAN["blocks"]]:
            c = train(k or None, tmp)
            assert c == train(k or None)
            curves[k] = c[0]
        before, after = assess()["all"], assess(tmp)["all"]
        assert before != after
        hashes = []
        for p in cases():
            events, calls = trial(*p, curve=curves[p[-1]])
            h = digest(canonical(dict(events=events, registrations=calls)).encode())
            if h != ledger[label(p)]["sha256"]:
                raise ValueError(("holdout leakage", p))
            hashes.append(h)
    c = rate(0)
    cells = list(c.cells)
    old, source = cells[4]
    cells[4] = (old + 1, source)
    key = (4902, "equal", "X", "S01", "tree_rate", 0)
    forced = {
        1: decision(
            read_log(root / "raw", label((4902, "equal", "Y", "S01", "tree_rate", 0)))["events"], 1
        )["winner"]["ids"]
    }
    release = []
    for v in (c, Curve(tuple(cells))):
        log, _ = trial(*key, curve=v, force=forced)
        release.append(next(e["t_us"] for e in log if e["event"] == "release" and e["stage"] == "V"))
    assert release[1] == release[0] + 1
    dump(
        root / "tables/isolation.json",
        dict(
            old=before,
            new=after,
            cases=len(hashes),
            digest=digest(canonical(hashes).encode()),
            release=release,
        ),
    )
    print("101x holdout independent", len(hashes), "training +1", release)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if len(sys.argv) > 2:
        regression(root, Path(sys.argv[2]))
    explain(root)
    isolate(root)
