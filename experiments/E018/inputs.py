"""Frozen content mapping, no future data in the public voting view."""

from pathlib import Path
import json
from experiments.E016.inputs import dataset, TIER
from experiments.E016.fit import fit
from experiments.E013.work import CODES
from specsim.staged import Layers

P = json.loads(Path(__file__).with_name("plan.json").read_bytes())


def aliases(f, rotation):
    group = next(g for g in P["groups"] if f in g)
    i = group.index(f)
    return {f + c: group[(i + rotation * k) % 4] + c for k, c in enumerate("ABCD")}


def config(f, rule, q, e, tau, arrival="orig", rotation=0, term="equal", case="example", **pricing):
    groups, src = dataset()
    arrival_times = P["arrivals"][arrival]
    first = {}
    req = []
    for k, (i, who) in enumerate(aliases(f, rotation).items()):
        row = groups[who[:3]][k]
        if row["id"] != who:
            raise ValueError("source")
        req.append(
            dict(row, id=i, source_id=who, input_ids=CODES[who]["ids"], arrival_us=arrival_times[k])
        )
        first.update({(i, p): edges for (rid, p), edges in src.first.items() if rid == who})
    g = TIER if term == "tiered" else [(14000, 6000)] * 4
    deadlines = {
        r["id"]: dict(first_budget_us=a, period_us=b) for r, (a, b) in zip(req, g, strict=True)
    }
    return dict(
        requests=req,
        source=Layers(first, None),
        curve=fit()[0],
        d_quote=q,
        d_exec=e,
        rule=rule,
        case=case,
        deadlines=deadlines,
        tau=tau,
        **pricing,
    )
