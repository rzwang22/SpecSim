"""Offline schedule and forest reference. No production policy or event replay."""

from collections import Counter, defaultdict
import json
from experiments.E006.ledger import encoded
from experiments.E009.reference import derive
from experiments.E010.check import inputs as legacy
from experiments.E010.reference import Timed, timing
from experiments.E011.cutoff import derive_cut
from experiments.E011.subsets import RULES, enumerate_forest
from specsim.experiment_config import decode, fields, require


def inputs(raw):
    source = fields(decode(raw), "$", ("version", "cases"), {})
    require(type(source["version"]) is int and source["version"] == 4, "version", "expected 4")
    variants = []
    for c in source["cases"]:
        item = c.copy()
        fixed = item.pop("fixed")
        require(
            isinstance(fixed, list)
            and len(fixed) == len(set(fixed))
            and all(k in ["ar_single", *c["policies"]] for k in fixed),
            "fixed",
            "unsupported controls",
        )
        require(all(p in (*RULES, "trim", "efficiency") for p in c["policies"]), "policy", "unsupported")
        require(isinstance(c["rules"], list) and c["rules"], "rules", "empty rules")
        if fixed:
            item["rules"] = c["rules"] + [{"cap": i} for i in range(1, c.get("m", 1))]
        variants.append(item)
    doc, items = legacy(json.dumps(dict(version=3, cases=variants)), selectors=RULES)
    doc["version"] = 4
    for c, src in zip(doc["cases"], source["cases"], strict=True):
        c.update(fixed=src["fixed"], rules=src["rules"])
    return doc, [
        (tag, c, m)
        for tag, c, m in items
        if not tag["cap"] or not c["fixed"] or tag["policy"] in c["fixed"]
    ]


class Oracle(Timed):
    def __init__(self, tag, case, model):
        super().__init__(tag, case, model)
        self.tag = tag
        self.fees = tuple(case[k] for k in "dxy")
        self.failed = set()
        self.consumed = {}
        self.proofs = []
        if tag["policy"] in RULES:
            self.forest_rule = self.select

    def __call__(self, number, now, old, fifo, *, committed):
        # A resident has just committed all newly produced tokens at this boundary.
        for rid, c in committed.items():
            last = self.consumed.get(rid, 0)
            term = self.terms[rid]
            for j in range(last, c):
                if self.starts[rid] + term["first_budget_us"] + j * term["period_us"] < now:
                    self.failed.add(rid)
            self.consumed[rid] = c
        return super().__call__(number, now, old, fifo, committed=committed)

    def select(self, trees, _unused, limits, rate, _overhead):
        members = []
        for tree in trees:
            r = tree.rid
            term = self.terms[r]
            p = dict(
                request_id=r,
                rank=self.order.index(r),
                s=self.starts[r],
                F=term["first_budget_us"],
                P=term["period_us"],
                c=len(tree.root),
                h=r not in self.failed,
            )
            members.append((p, tree.root, limits[r] - len(tree.root), tree.cap, tree.scores))
        a = enumerate_forest(
            self.tag["policy"], members, self.tag["B"], self.records[-1]["t_us"], *self.fees, rate
        )
        self.proofs.append(a)
        return [(r, path, 2) for r, path in a["choices"][a["chosen"]]["ids"]], a


def expected(tag, case, model, log):
    oracle = Oracle(tag, case, model)
    key = tag["case_id"]
    if log[0].get("protocol") != "online-4":
        raise ValueError("wrong protocol")
    clean = [dict(log[0], protocol="online-2")]
    observed = []
    for event in log[1:]:
        e = event.copy()
        if e["event"] == "arrival":
            request = e["request_id"]
            public = {k: e.pop(k) for k in ("first_budget_us", "period_us")}
            if encoded(public) != encoded(oracle.terms[request]):
                raise ValueError(f"{key} {request} budget")
        if tag["policy"] in RULES and e["event"] == "select":
            observed.append(e.pop("analysis"))
        clean.append(e)
    rows, calls, arrivals = derive(tag, case, model, clean, oracle=oracle)
    timing(key, oracle, rows)
    rows.update(derive_cut(rows))
    rows["frontier"] = []
    for i, (proof, found) in enumerate(zip(oracle.proofs, observed, strict=True)):
        step = rows["steps"][i]
        if encoded(proof) != encoded(found):
            raise ValueError(f"{key} step {i + 1} subtree evidence differs")
        for record in proof["choices"]:
            chosen = record["k"] == proof["chosen"]
            if chosen and record["C"] != step["sync_us"]:
                raise ValueError("unmatched forecast")
            rows["frontier"].append(
                dict(
                    case_id=key,
                    step=i + 1,
                    policy=tag["policy"],
                    producer=step["producer"],
                    chosen=chosen,
                    **{k: proof[k] for k in ("members", "t0", "t_D", "C0", "H0", "g")},
                    **record,
                )
            )
    rows["event_count"] = len(log)
    return rows, calls, arrivals


def trajectory(tag, rows):
    by_step = defaultdict(list)
    accepted = [{} for _ in rows["steps"]]
    for c in rows["candidates"]:
        if c["selected"]:
            by_step[c["step"]].append((c["pick_order"], [c["request_id"], c["path"]]))
        if c["accepted"]:
            a = accepted[c["step"] - 1]
            r = c["request_id"]
            a[r] = max(c["path"], a.get(r, ""), key=len)
    jobs = rows["works"]
    busy = Counter()
    times = defaultdict(list)
    for job in jobs:
        busy[job["stage"]] += job["duration_us"]
    for token in rows["tokens"]:
        times[token["request_id"]].append(token["t_us"])
    ok = [q["request_id"] for q in rows["slo_requests"] if q["prefix_ok"]]
    return dict(
        tag,
        events=rows["event_count"],
        jobs=len(jobs),
        actions=[d["a"] for d in rows["decisions"]],
        sync=[s["sync_us"] for s in rows["steps"] if s["sync_us"] is not None],
        times=dict(times),
        busy=dict(busy),
        logical=[j["L"] for j in jobs if j["stage"] == "V"],
        physical=[j["P"] for j in jobs if j["stage"] == "V"],
        picks=[[pair for _, pair in sorted(by_step[s["step"]])] for s in rows["steps"] if s["producer"]],
        W=[c["W"] for c in rows["frontier"] if c["chosen"]],
        matches=accepted,
        accepted=rows["summary"][0]["accepted"],
        ok=ok,
        passed=len(ok),
    )
