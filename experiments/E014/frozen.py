"""Evaluate the k shortcut only on frozen public states, without advancing a clock."""

from collections import defaultdict
from fractions import Fraction
from experiments.E012.codec import pack
from experiments.E013.work import DATA, read
from specsim.budget import Offer, Option
from specsim.policy import Node
from specsim.forest import Forest, MemberTime, select_vectors
from .fit import train


def public(batch, clocks, t0, d):
    offers = []
    for m, clock in zip(batch, clocks, strict=True):
        who = m["id"]
        root = pack(m["prefix"])
        opts = []
        for p, q in m["pool"]:
            key = root + pack(p)
            opts.append(
                Option(Node(key, who, key, key[-1], key[:-1] if len(p) > 1 else None, "D", 1), q)
            )
        offers.append(Offer(who, clock.rank, root, 12 - len(root), 1, "D", 3, 0, 0, tuple(opts)))
    return Forest(4, tuple(offers), t0, t0 + d, tuple(clocks))


def scan():
    v = train()[0]
    records = []
    states = {}

    def rate(a):
        return Fraction(a["N"], a["T"])

    for t in read(DATA / "work.jsonl.gz"):
        if t["policy"] == "ar_single":
            continue
        batch = t["members"]
        key = tuple((m["id"], tuple(m["prefix"])) for m in batch)
        people = [MemberTime(m["id"], i, 0, 1, 1, len(m["prefix"]), True) for i, m in enumerate(batch)]
        frame = public(batch, people, 0, 4902)
        _, a = select_vectors("tree_rate", frame, v, tuple(len(m["x"]) for m in batch))
        by_k = defaultdict(list)
        for row in a["representatives"]:
            by_k[row["k"]].append(row)
        short = {k: max(g, key=lambda item: (item["N"], rate(item))) for k, g in by_k.items()}
        best = max(short.values(), key=rate)
        flags = (
            any(len({r["V"] for r in group}) > 1 for group in by_k.values()),
            any(rate(short[k]) < max(map(rate, g)) for k, g in by_k.items()),
            rate(best) < rate(a["winner"]),
        )
        if states.setdefault(key, flags) != flags:
            raise ValueError("duplicate disagreement")
        records.append(
            dict(case=t["case"], step=t["step"], state=key, flags=flags, best=a["winner"], pruned=best)
        )

    def counts(v):
        return [len(v), *map(sum, zip(*v))]

    return dict(steps=counts([r["flags"] for r in records]), states=counts(states.values())), records
