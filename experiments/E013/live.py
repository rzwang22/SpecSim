"""Only the D and V completion adapters differ. No lookup table and no second scheduler."""

from functools import partial
from specsim.engine import Engine
from specsim.online import Online
from specsim.policy import Plan
from specsim.pricing import Priced
from specsim.admission import Admission
from specsim.forest import select
from specsim.shape import tariff
from specsim.verification import TreeVerifier
from specsim.drafters import tree
from specsim.forest_replay import replay
from experiments.E012.codec import pack, unpack, PLAN
from .work import member
from . import backend


class Live(Online):
    def drafted(self, work):
        batch = [
            member(i, unpack(s.prefix)) for i, s in zip(work.members, self.inputs[work.id], strict=True)
        ]
        pools, _ = backend.draft(self.draft_net, batch)
        for m, pool in zip(batch, pools, strict=True):
            owner = self.members[m["id"]]
            root = pack(m["prefix"])
            scores = [[root + pack(path), q] for path, q in pool]
            owner._draft = tree({root: [p for p, _ in scores]})
            owner._scores = {root: scores}
        super().drafted(work)

    def verified(self, work):
        batch = [
            member(
                i["request_id"], unpack(i["prefix"]), [unpack(p[len(i["prefix"]) :]) for p in i["paths"]]
            )
            for i in self.inputs[work.id]
        ]
        preds, _ = backend.verify(self.target_net, batch)
        for m, pred in zip(batch, preds, strict=True):
            # Reconstruct only this call's actual model predictions along the matched path.
            y, _, _ = backend.descend(m["paths"], pred, 12 - len(m["prefix"]))
            self.members[m["id"]]._verify = TreeVerifier(pack(m["prefix"] + y), 12)
        super().verified(work)


def run(flow, draft, target):
    prices = tariff({k:v for k,v in PLAN["tariffs"][0].items() if k!="id"})
    resources = dict(D="draft", X="link", V="verify", Y="link")
    ctl = Live(
        {},
        "single",
        2,
        dict(D=2, V=prices.record(), X=0, Y=0),
        resources,
        [],
        4,
        Priced(partial(select, "deadline_tree")),
        prices,
    )
    ctl.policy = "deadline_tree"
    ctl.draft_net, ctl.target_net = draft, target
    ctl.timed_tree = True
    ctl.selection_ns = None
    ctl.protocol = "online-4"
    ctl.admission = Admission("deadline", 2, True)
    notices = []
    for rank, letter in enumerate("ABCD"):
        rid = flow + letter
        f, p = PLAN["objectives"]["tiered"][rank]
        cfg = dict(
            id=rid,
            method="tree",
            prompt=PLAN["prompts"][rid],
            private_target="",
            limit=12,
            depth=2,
            capacity=4,
            budget=3,
            service=dict(first_budget_us=f, period_us=p),
        )
        notices.append((PLAN["arrival_us"][rank], rank, cfg))
    log = Engine(
        flow + "-fixed-deadline_tree-B4#tiered@deadline",
        Plan((), {}, {}, (), None, None, {}),
        ctl.latency,
        None,
        [],
        controller=ctl,
        notifications=notices,
    ).run()
    replay(log)
    return log
