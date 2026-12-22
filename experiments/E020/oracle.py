"""Independent standard-library accounting, scheduling and input verification."""

from collections import Counter
from itertools import product
from hashlib import sha256
from experiments.E019.reference import (
    Cost,
    derive,
    compare,
    describe,
    rows,
    check,
    same,
    unique,
    digest,
    S,
    N,
    A,
)


class Separate(Cost):
    resources = dict(Cost.resources, S="control")

    def header(self):
        return dict(super().header(), protocol="priced-3", terms=dict(self.terms, decision="keyed"))

    def invoice(self, k, t, details, group):
        if k == "S":
            return t
        n = super().invoice(k, t, details, group)
        if k == "D1":
            self.key = details["physical_key"]
        return n

    def after_publish(self, emit, job, roots, wid):
        debit = self.full[self.key] - self.paid
        check(debit >= 0, "negative allocation")
        emit("decision", source=wid, key=self.key, cost=debit, frozen=roots)
        if debit:
            job("S", debit, dict(n=0, width=0, pad=0), source=wid, decision_key=self.key, frozen=roots)


def verify(case, raw, prices):
    f, a, k, b, t = case.split("-")
    fee = prices[("R0" if k == "S" else k) + b] if k != "P" else None
    sched = (Separate if k == "S" else Cost)(f, int(b), int(t), "R", fee)
    if k == "S":
        sched.full = prices["R+" + b]
    result, _, model = derive(("4902", f, "equal", a), case, switch=sched)
    compare(case, raw, model)
    return describe(result, model, sched, "orig")[0]


def tsv(lines, header, expected):
    check(lines and lines[0] == "\t".join(header.split()), header)
    target = ["\t".join(map(str, x)) for x in expected]
    check(len(set(target)) == len(target) and Counter(lines[1:]) == Counter(target), header)


def labels():
    for f, a in product(S + N, A):
        for k, b in [("P", 0), *product(["R0", "R+"], range(19001, 19004))]:
            for t in (0, 750, 800, 1700):
                yield f"{f}-{a}-{k}-{b}-{t}"
        if f in N:
            for b in range(19001, 19004):
                for t in [0, 750, 800]:
                    yield f"{f}-{a}-S-{b}-{t}"
            if a != "A":
                for k, b in product(("RB", "RS", "Rsep"), range(19001, 19004)):
                    yield f"{f}-{a}-{k}-{b}-750"
                for tag, h in [
                    ("P-0", 1065),
                    ("R0-19001", 691),
                    ("R0-19002", 718),
                    ("R0-19003", 706),
                    ("R+-19001", 729),
                    ("R+-19002", 755),
                    ("R+-19003", 751),
                ]:
                    for t in [h - 1, h]:
                        if t != 750:
                            yield f"{f}-{a}-{tag}-{t}"


def validate(src, rates):
    names = set(labels())
    check(set(p.name for p in (src / "raw").iterdir()) == {n + ".gz" for n in names}, "raw domain")
    ix, cs, js = [unique(rows(src / (s + ".gz")), names) for s in ("index", "cases", "jobs")]
    pair = unique(
        [(n, [d, u]) for n, d, u in rows(src / "pairs.gz")], {i for i in names if "-IT-" in i}
    )
    summary = []
    split = []
    pred = []
    for name in sorted(names):
        p = src / "raw" / (name + ".gz")
        (raw,) = rows(p)
        x = verify(name, raw, rates)
        same(cs[name], x, name)
        same(
            ix[name],
            [
                sha256(p.read_bytes()).hexdigest(),
                len(raw["events"]),
                len(raw["registrations"]),
                digest(raw["registrations"]),
            ],
            name,
        )
        same(
            js[name],
            [
                [e["step"], e["stage"], e.get("physical_key"), e["t_us"], e["duration_us"]]
                for e in raw["events"]
                if e["event"] == "start"
            ],
            name,
        )
        f, a, k, b, t = name.split("-")
        if k == "S":
            alt = name.replace("-S-", "-R+-")
            y = cs[alt]
            same(
                [j for j in js[name] if j[1] in ("W", "V")],
                [j for j in js[alt] if j[1] in ("W", "V")],
                "projection",
            )
            same(x["people"], y["people"], "split delivery")
            check(x["busy"]["S"] + x["busy"]["D1"] == y["busy"]["D1"], name)
            split.append(
                [
                    name,
                    x["ticks"],
                    x["switches"],
                    x["jobs"]["S"],
                    x["busy"]["S"],
                    x["busy"]["D1"],
                    y["busy"]["D1"],
                    x["busy"]["V"],
                ]
            )
        if a == "A" and t == "0" and f in N and k != "S":
            pred.append([k, b, f, *[cs[name.replace("-A-", "-" + arm + "-")]["ticks"] for arm in A]])
        if a != "IT":
            continue
        l = name.replace("-IT-", "-L-")
        y = cs[l]
        extra = [x["busy"].get(j, 0) - y["busy"].get(j, 0) for j in ("W", "S")] + [
            x["idle"] - y["idle"]
        ]
        terms = []
        flat = []
        for s in ("D1", "V"):
            left, right = [
                Counter((h, d) for _, stage, h, _, d in js[n] if stage == s) for n in (name, l)
            ]
            common = left & right
            net = sum(v * u for (_, v), u in (left - right).items()) - sum(
                v * u for (_, v), u in (right - left).items()
            )
            flat.extend([left.total(), right.total(), common.total(), net])
            for key in left | right:
                h, d = key
                terms.append(
                    [h, s, d, left[key], right[key], common[key], (left[key] - right[key]) * d]
                )
        same(pair[name], [extra, sorted(terms)], name)
        check(x["ticks"] - y["ticks"] == sum(extra) + flat[3] + flat[7], name)
        summary.append([name, x["ticks"], y["ticks"], x["ticks"] - y["ticks"], *extra, *flat])
    for file, header, vals in [
        ("forecast", "tariff block flow A L IT", pred),
        ("net", "case IT L delta W S idle Di Dl Dcommon Dnet Vi Vl Vcommon Vnet", summary),
        ("split", "case ticks switches S_jobs S_busy D1_busy folded_D1_busy V_busy", split),
    ]:
        tsv((src / (file + ".tsv")).read_text().splitlines(), header, vals)
    return [len(ix), sum(v[1] for v in ix.values()), sum(v[2] for v in ix.values())]
